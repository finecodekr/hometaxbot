"""브라우저 자동화 공통 코드.

브라우저를 띄우는 쪽과 예외를 잡는 쪽이 같은 드라이버(patchright)를 쓰도록
이 패키지 밖에서도 여기서 가져다 쓴다.
"""
import logging
import platform
import subprocess
import sys
import time
import urllib.request

from patchright.sync_api import Error, Page, TimeoutError, sync_playwright

logger = logging.getLogger(__name__)


def chrome_user_agent(version):
    """headless 기본 UA의 'HeadlessChrome'은 홈택스에서 차단되므로 일반 Chrome UA를 만든다."""
    os_tokens = {'Darwin': 'Macintosh; Intel Mac OS X 10_15_7',
                 'Windows': 'Windows NT 10.0; Win64; x64'}
    os_token = os_tokens.get(platform.system(), 'X11; Linux x86_64')
    return f'Mozilla/5.0 ({os_token}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Safari/537.36'


class PlaywrightController:
    """브라우저 탭 하나를 잡고 dialog를 받아 두는, 사이트별 브라우저 컨트롤러의 공통 기반.

    탭을 얻는 방법은 셋이다.

    - 기본: 브라우저를 직접 띄우고 close()에서 닫는다.
    - cdp_port를 주면: 그 포트에 떠 있는 브라우저에 CDP로 접속하고, 없으면 그 포트로 띄운 뒤 접속한다.
      이 브라우저는 close()하거나 프로세스가 끝나도 남아서 다음에 다시 접속할 수 있다. 끄려면 quit()을 부른다.
      user_data_dir을 주지 않으면 임시 프로필 폴더를 쓰고 브라우저가 꺼질 때 지워진다.
    - page_source를 주면: 그 함수가 돌려주는 탭을 쓴다. 여러 컨트롤러가 브라우저 하나를 나눠 쓰는 앱을 위한 것이다.
      launch()할 때마다 함수를 부르고, 탭이 바뀌었으면(닫혀서 새로 열렸으면) 새 탭으로 옮겨 탄다.
      close()는 자기 탭만 닫는다.
    """

    name = '브라우저'  # dialog 로그에 찍는 사이트 이름
    launch_args = ["--window-size=1440,900",
                   "--disable-features=Translate,MediaRouter,PasswordManager,"
                   "AutofillServerCommunication,AutofillEnableAccountWalletStorage",
                   "--password-store=basic",
                   "--use-mock-keychain"]

    def __init__(self, headless=True, page_source=None, cdp_port=None, user_data_dir=None):
        self.headless = headless
        self.page_source = page_source
        self.cdp_port = cdp_port
        self.user_data_dir = user_data_dir
        self.playwright = None
        self.browser = None
        self.context = None
        self.page: Page = None
        self.dialog_messages = []

    def __enter__(self):
        self.launch()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def is_running(self):
        return self.page is not None and not self.page.is_closed()

    def launch(self):
        """쓸 탭을 준비해 돌려준다. 이미 준비돼 있으면 그대로 돌려준다."""
        if self.page_source is not None:
            page = self.page_source()
        elif self.is_running():
            return self.page
        else:
            page = None
            if self.context is not None:
                try:
                    page = self.context.new_page()
                except Error as error:
                    logger.info("브라우저가 닫혀 있어 다시 실행: %s", error)
            if page is None:
                self.close()
                self.playwright = sync_playwright().start()
                if self.cdp_port:
                    if not self.cdp_ready():
                        self.launch_cdp_browser()
                    self.browser = self.playwright.chromium.connect_over_cdp(self.cdp_url())
                    context = self.browser.contexts[0]
                    page = context.pages[0] if context.pages else context.new_page()
                else:
                    # headless에서는 기본 headless_shell이 sec-ch-ua에 HeadlessChrome을 노출하므로 풀 Chromium을 쓴다.
                    launch_kwargs = {'headless': self.headless, 'args': self.launch_args}
                    context_kwargs = {'no_viewport': True}
                    if self.headless:
                        launch_kwargs['channel'] = 'chromium'
                        context_kwargs = {'viewport': {'width': 1440, 'height': 900}}

                    logger.info("브라우저 실행")
                    self.browser = self.playwright.chromium.launch(**launch_kwargs)
                    if self.headless:
                        context_kwargs['user_agent'] = chrome_user_agent(self.browser.version)
                    page = self.browser.new_context(**context_kwargs).new_page()

        if page is not self.page:
            self.page = page
            self.context = page.context
            page.on("dialog", self._accept_dialog)
            self.prepare()
        return self.page

    def prepare(self):
        """새 탭을 잡았을 때 한 번 하는 사이트별 준비. 필요한 컨트롤러가 재정의한다."""

    def close(self):
        if self.page_source is not None:
            logger.debug("%s 탭 닫기", self.name)
            try:
                if self.is_running():
                    self.page.close()
            except Error as error:
                logger.debug("%s 탭 닫기 생략: %s", self.name, error)
        else:
            logger.debug("브라우저 종료")
            for closer in (self.context and self.context.close,
                           self.browser and self.browser.close,
                           self.playwright and self.playwright.stop):
                if not closer:
                    continue
                try:
                    closer()
                except Error as error:
                    logger.debug("브라우저 종료 생략: %s", error)
            self.playwright = None
            self.browser = None
        self.context = None
        self.page = None
        self.dialog_messages = []

    def quit(self):
        """cdp_port로 띄워 둔 브라우저를 끈다. 떠 있지 않으면 새로 띄우지 않는다. 임시 프로필 폴더는 꺼지면서 지워진다."""
        if self.cdp_port and self.cdp_ready():
            self.launch()
            self.browser.new_browser_cdp_session().send("Browser.close")
            self.wait_cdp(ready=False)
        self.close()

    def launch_cdp_browser(self):
        """cdp_port로 접속할 브라우저를 띄운다. 이 프로세스가 끝나도 남도록 hold_cdp_browser()를 별도 프로세스로 돌린다."""
        logger.info("브라우저 실행: cdp_port=%s", self.cdp_port)
        subprocess.Popen([sys.executable, "-m", "hometaxbot.playwright", str(self.cdp_port),
                          str(int(self.headless)), str(self.user_data_dir or ""), *self.launch_args],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.wait_cdp(ready=True)

    def cdp_url(self):
        return f"http://127.0.0.1:{self.cdp_port}"

    def cdp_ready(self):
        """cdp_port에 브라우저가 떠 있는지."""
        try:
            urllib.request.urlopen(f"{self.cdp_url()}/json/version", timeout=1).close()
            return True
        except OSError:
            return False

    def wait_cdp(self, ready, timeout=30):
        """cdp_port의 브라우저가 뜰(ready=True) 때까지, 또는 꺼질(ready=False) 때까지 기다린다."""
        deadline = time.monotonic() + timeout
        while self.cdp_ready() != ready:
            if time.monotonic() > deadline:
                raise RuntimeError(f"브라우저(cdp_port={self.cdp_port})가 {'뜨지' if ready else '꺼지지'} 않았습니다.")
            time.sleep(0.2)

    def bring_to_front(self):
        if self.is_running():
            self.page.bring_to_front()

    def _accept_dialog(self, dialog):
        message = (dialog.message or '').strip()
        if message:
            logger.info("%s alert: %s", self.name, message)
            self.dialog_messages.append(message)
        dialog.accept()

    def clear_dialogs(self):
        self.dialog_messages.clear()

    def raise_dialog_error(self):
        """받아 둔 dialog가 있으면 가장 먼저 뜬 것을 실패 사유로 삼아 예외를 낸다."""
        if self.dialog_messages:
            raise self.dialog_error(self.dialog_messages.pop(0))

    def dialog_error(self, message):
        """dialog 메시지를 예외로 바꾼다. 사이트별로 재정의한다."""
        return RuntimeError(message)


def hold_cdp_browser(cdp_port, headless, user_data_dir, *launch_args):
    """patchright로 브라우저를 띄워 cdp_port를 열고, 브라우저가 꺼질 때까지 붙잡고 있는다.

    patchright가 띄운 브라우저는 띄운 프로세스가 끝나면 같이 꺼지므로 `python -m hometaxbot.playwright`로 따로 돌린다.
    접속하는 쪽은 브라우저의 기본 컨텍스트를 쓴다.
    """
    with sync_playwright() as playwright:
        launch_kwargs = {'headless': headless == '1', 'args': [f"--remote-debugging-port={cdp_port}", *launch_args]}
        if launch_kwargs['headless']:
            # 기본 컨텍스트에는 UA를 실행 인자로만 줄 수 있어서, 같은 Chromium을 잠깐 띄워 버전을 먼저 읽는다.
            probe = playwright.chromium.launch(channel='chromium')
            launch_kwargs['channel'] = 'chromium'
            launch_kwargs['args'].append(f"--user-agent={chrome_user_agent(probe.version)}")
            probe.close()

        if user_data_dir:
            context = playwright.chromium.launch_persistent_context(user_data_dir, no_viewport=True, **launch_kwargs)
            # 리스너가 없으면 이 프로세스의 patchright가 dialog를 먼저 닫아 버린다. 처리는 접속한 쪽이 한다.
            context.on("dialog", lambda dialog: None)
        else:
            context = playwright.chromium.launch(**launch_kwargs).new_context()
        context.wait_for_event("close", timeout=0)


if __name__ == "__main__":
    hold_cdp_browser(*sys.argv[1:])
