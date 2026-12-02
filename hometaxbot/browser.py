import logging
import re
import time
from contextlib import contextmanager

from hometaxbot import AuthenticationFailed
from hometaxbot.crypto import cert_file_paths
from hometaxbot.playwright import Error, PlaywrightController
from hometaxbot.scraper import HometaxScraper


logger = logging.getLogger(__name__)

AGENT_INPUT = "input[title='세무대리인 관리번호 입력']"
TAX_AGENT_CONFIRM_TEXT = "세무대리 관리번호로 로그인 하시겠습니까?"
CLOUD_PROMPT_TEXT = "인증서 클라우드서비스에 저장할까요?"
MAIN_READY_TEXTS = ('님께 추천하는 메뉴', '세무 업무 가이드 맵',
                    '세무일정별 자주 찾는 메뉴', '세무대리인 맞춤 메뉴')

# 인증서 창에 뜨는 실패 문구와 프롬프트 문구. 위에 있는 것부터 확인한다.
CERT_FAILURES = [("PFX 인증서 비밀번호가 틀렸습니다.", "인증서 비밀번호가 틀렸습니다."),
                 ("인증서 비밀번호가 맞지않습니다.", "인증서 비밀번호가 틀렸습니다."),
                 ("홈택스에 등록된 인증서가 아닙니다", "홈택스에 등록된 인증서가 아닙니다."),
                 ("폐지된 인증서입니다", "폐지된 인증서입니다.")]
CERT_PROMPTS = [(CLOUD_PROMPT_TEXT, "cloud_prompt"),
                ("비밀번호를 다시 입력하세요.", "cert_password_prompt")]


class HometaxBrowser(PlaywrightController):
    """홈택스에 브라우저로 로그인하는 컨트롤러."""

    name = '홈택스'

    def prepare(self):
        # 인증서 모듈이 기기 내 앱에 접근할 때 뜨는 권한 창을 미리 허용해 둔다.
        self.context.grant_permissions(["local-network-access"], origin="https://hometax.go.kr")

    def dialog_error(self, message):
        return AuthenticationFailed(message)

    def session_map(self):
        """서버 세션 정보(sessionMap)를 조회한다.

        화면의 로그아웃 링크는 로딩 중 잠깐 잘못 보일 수 있어 서버 세션을 기준으로 삼는다.
        HometaxScraper.check_authenticated와 같은 주소, 같은 기준이다.
        """
        response = self.context.request.post(
            "https://www.hometax.go.kr/permission.do",
            params={"screenId": "index"},
            data='<map id="postParam"><popupYn>false</popupYn></map>',
            headers={"Content-Type": "application/xml; charset=UTF-8"})
        return response.json().get("resultMsg", {}).get("sessionMap") or {}

    def is_logged_in(self):
        return bool(self.session_map().get("pubcUserNo"))

    def wait_until(self, check, timeout=30):
        """check()가 truthy 값을 돌려줄 때까지 기다린다. 그 사이 alert가 뜨면 바로 실패시킨다."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.raise_dialog_error()
            result = check()
            if result:
                return result
            self.page.wait_for_timeout(200)
        self.raise_dialog_error()
        raise AuthenticationFailed("시간 초과로 로그인에 실패했습니다.")

    def open_hometax(self):
        page = self.launch()
        logger.info("홈택스 접속")
        page.goto("https://hometax.go.kr", wait_until="load")
        page.locator("a[title='로그인']").or_(page.get_by_text("로그아웃", exact=True)).first.wait_for(state="visible")
        self.close_hometax_popups()
        return page

    def open_login_page(self):
        """로그인 화면을 연다. 이미 로그인된 세션이면 열지 않고 True를 돌려준다."""
        logger.info("홈택스 로그인 화면 열기")
        self.open_hometax()
        if self.is_logged_in():
            logger.info("이미 로그인 상태")
            return True
        logger.info("로그인 버튼 클릭")
        self.page.locator("a[title='로그인']:visible").first.click()
        logger.info("로그인 화면 로딩 대기")
        self.page.locator("a.certibtn:visible, input[name='iptUserId']:visible").first.wait_for(state="visible")
        self.close_hometax_popups()
        return False

    def login_with_certificate(self, certificate, password, open_login_page=True):
        """certificate는 pfx/p12 파일, der/key 파일 목록, 또는 그 둘이 든 폴더."""
        certificate = cert_file_paths(certificate)

        logger.info("홈택스 인증서 로그인 시작")
        if open_login_page:
            if self.open_login_page():
                logger.info("이미 로그인 상태라 인증서 로그인을 건너뜀")
                return

        with self.closing_popup_windows():
            self.clear_dialogs()
            if not self.page.locator("#dscert").is_visible():
                logger.info("공동·금융인증서 버튼 클릭")
                self.page.locator("a.certibtn:visible, "
                                  "a[title='공동·금융인증서 새창열림']:visible").first.click()

            self.close_hometax_popups()
            logger.info("인증서 iframe 대기")
            cert = self.page.frame_locator("#dscert")
            cert.locator("#in_browser").wait_for(state="visible")
            cert.locator(".blockUI:visible").first.wait_for(state="hidden")

            logger.info("브라우저 인증서 선택")
            cert.locator("#in_browser").click()
            cert.locator(".blockUI:visible").first.wait_for(state="hidden")
            cert.locator("#filefile2").wait_for(state="visible")
            logger.info("인증서 파일 입력")
            cert.locator("#filefile2").set_input_files(certificate)

            logger.info("인증서 비밀번호 입력 및 확인 클릭")
            # set_input_files 직후 가상키보드(TransKey)가 비동기로 붙기 전에 한 번의 JS 실행으로 처리한다.
            self.submit_cert_password("add_browser_password", ".n_blue_btn #btn_common_confirm", password)

            state = self.wait_cert_state()
            if state == "cloud_prompt":
                logger.info("인증서 클라우드 저장 취소")
                cert.locator("a.occui_bt_gray2", has_text="취소").click(force=True)
                cert.get_by_text(CLOUD_PROMPT_TEXT).first.wait_for(state="hidden")
                if cert.locator("a.occui_bt_blue", has_text="확인").count():
                    logger.info("인증서 클라우드 저장 취소 확인")
                    cert.locator("a.occui_bt_blue", has_text="확인").click(force=True)
                    cert.locator("a.occui_bt_blue:visible").first.wait_for(state="hidden")
                state = self.wait_cert_state()
            if state == "cert_password_prompt":
                logger.info("인증서 비밀번호 재입력 및 최종 확인 클릭")
                self.submit_cert_password("input_cert_pw", "#btn_confirm_iframe", password)
                state = self.wait_cert_state()
            if state != "done":
                raise AuthenticationFailed(f"인증서 로그인 상태 확인 실패: {state}")

            if (not self.page.get_by_text(TAX_AGENT_CONFIRM_TEXT).first.is_visible()
                    and not self.page.locator(AGENT_INPUT).first.is_visible()):
                self.wait_hometax_main()
                if not self.is_logged_in():
                    raise AuthenticationFailed("인증서 로그인 후 서버 세션이 로그인 상태가 아닙니다.")
            self.close_hometax_popups()
            logger.info("홈택스 인증서 로그인 완료: %s", self.page.url)

    def login_as_tax_agent(self, cta_admin_no, cta_password):
        logger.info("세무대리인 로그인 시작")
        confirm_text = self.page.get_by_text(TAX_AGENT_CONFIRM_TEXT).first
        if confirm_text.is_visible():
            logger.info("세무대리인 관리번호 로그인 확인")
            self.page.locator(".w2_proc_modal:visible").first.wait_for(state="hidden")
            if confirm_text.is_visible():
                self.page.locator("input[value='확인']:visible").first.click(force=True)

        agent_input = self.page.locator(AGENT_INPUT).first
        agent_input.wait_for(state="visible")
        logger.info("세무대리인 관리번호 입력")
        agent_input.fill(cta_admin_no)
        logger.info("세무대리인 비밀번호 입력")
        self.page.locator("input[title='비밀번호 입력']").fill(cta_password)
        logger.info("세무대리인 로그인 버튼 클릭")
        self.clear_dialogs()
        self.page.locator("input[value='로그인']").click()

        logger.info("세무대리인 로그인 완료 대기")
        self.wait_hometax_main(tax_agent=True)
        logger.info("세무대리인 로그인 완료: %s", self.page.url)

    def login_as_tax_agent_sub_account(self, username, password,
                                       certificate, cert_password,
                                       cta_admin_no, cta_password):
        logger.info("홈택스 세무대리인 부서사용자 로그인 시작: username=%s", username)
        self.open_hometax()
        self.login_with_id(username, password)
        self.page.locator(f"#dscert, a.certibtn, {AGENT_INPUT}").first.wait_for(state="visible")
        self.close_hometax_popups()
        self.login_with_certificate(certificate, cert_password, open_login_page=False)
        self.login_as_tax_agent(cta_admin_no, cta_password)
        logger.info("홈택스 세무대리인 부서사용자 로그인 완료: %s", self.page.url)

    def login_with_userid(self, username, password, registration_no):
        logger.info("홈택스 아이디 로그인 시작: username=%s", username)
        self.open_hometax()
        self.clear_dialogs()
        self.login_with_id(username, password)
        logger.info("홈택스 아이디/비밀번호 제출")

        digits = "".join(ch for ch in str(registration_no) if ch.isdigit())
        if len(digits) < 7:
            raise ValueError("registration_no는 주민등록번호 앞 7자리가 필요합니다.")

        jumin1 = self.page.locator('input[name="iptUserJuminNo1"]:visible')
        self.wait_until(jumin1.is_visible)
        jumin1.fill(digits[:6])
        self.page.locator('input[name="iptUserJuminNo2"]:visible').fill(digits[6])
        self.clear_dialogs()
        self.page.locator('input[value="확인"]:visible').click()
        logger.info("아이디 로그인 2차 인증 제출")

        self.wait_until(self.is_logged_in)
        self.wait_until(self.main_ready)
        logger.info("홈택스 로그인 완료: %s", self.page.url)
        self.close_hometax_popups()

    def login_with_id(self, username, password):
        logger.info("아이디 로그인 탭 선택")
        self.page.get_by_text("아이디 로그인").first.click()
        logger.info("아이디/비밀번호 입력")
        self.page.locator("#mf_txppWframe_iptUserId:visible, "
                          "#mf_txppWframe_loginboxFrame_iptUserId:visible, "
                          "input[name='iptUserId']:visible").first.fill(username)
        self.page.locator("#mf_txppWframe_iptUserPw:visible, "
                          "#mf_txppWframe_loginboxFrame_iptUserPw:visible, "
                          "input[name='iptUserPw']:visible").first.fill(password)
        logger.info("로그인 버튼 클릭")
        self.page.locator('.basicLogin a[title="로그인"]:visible, input.btn_idlogin:visible').first.click()

    def wait_cert_state(self):
        """인증서 확인을 누른 뒤 인증서 창이나 페이지가 다음 상태가 될 때까지 기다린다."""
        cert_body = self.page.frame_locator("#dscert").locator("body")
        login_page_since = None

        def check():
            nonlocal login_page_since
            if self.page.locator("#dscert").is_visible():
                login_page_since = None
                cert_text = cert_body.inner_text()
                for text, message in CERT_FAILURES:
                    if text in cert_text:
                        raise AuthenticationFailed(message)
                for text, prompt in CERT_PROMPTS:
                    if text in cert_text:
                        return prompt
                return False

            if (self.page.get_by_text(TAX_AGENT_CONFIRM_TEXT).first.is_visible()
                    or self.page.locator(AGENT_INPUT).first.is_visible()
                    or self.page.get_by_text("로그아웃", exact=True).first.is_visible()):
                return "done"

            if "로그인" in self.page.title() and self.page.locator("a[title='로그인']:visible").count() > 0:
                login_page_since = login_page_since or time.monotonic()
                if time.monotonic() - login_page_since >= 3:
                    raise AuthenticationFailed("인증서 로그인 후 로그인 상태가 아닙니다.")
            else:
                login_page_since = None
            return False

        return self.wait_until(check)

    def main_ready(self):
        return any(self.page.get_by_text(text).first.is_visible() for text in MAIN_READY_TEXTS)

    def wait_hometax_main(self, tax_agent=False):
        self.page.bring_to_front()
        logger.info("메인 페이지 로딩 대기")
        session_ok = ((lambda: self.session_map().get("txaaYn") == "Y") if tax_agent
                      else (lambda: bool(self.session_map().get("tin"))))
        self.wait_until(lambda: (self.page.get_by_text("로그아웃", exact=True).first.is_visible()
                                 and not self.page.locator(AGENT_INPUT).first.is_visible()
                                 and self.main_ready()
                                 and session_ok()))

    def submit_cert_password(self, input_id, button_selector, password):
        """disabled로 막혀 있는 인증서 비밀번호 입력창에 값을 넣고 확인 버튼을 누른다."""
        self.page.frame(name="dscert").evaluate(
            """
            ([inputId, buttonSelector, password]) => {
                const input = document.getElementById(inputId);
                input.disabled = false;
                input.removeAttribute('disabled');
                input.value = password;
                input.setAttribute('value', password);
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
                const layout = document.getElementById(`${inputId}_layout`);
                if (layout) {
                    layout.style.display = 'none';
                    layout.style.pointerEvents = 'none';
                }
                document.querySelector(buttonSelector).click();
            }
            """, [input_id, button_selector, password])

    def scraper(self):
        """브라우저의 로그인 세션을 이어받은 HometaxScraper를 돌려준다."""
        scraper = HometaxScraper()
        scraper.login_with_cookies(self.context.cookies())
        return scraper

    def clear_session(self):
        """홈택스 쿠키를 지워 로그아웃 상태로 만든다. 다른 계정으로 로그인하기 전에 쓴다."""
        logger.debug("홈택스 세션 쿠키 삭제")
        self.context.clear_cookies(domain=re.compile(r"(^|\.)hometax\.go\.kr$"))

    @contextmanager
    def closing_popup_windows(self):
        """이 안에서는 팝업 윈도우를 뜨는 순간 닫는다. 버튼을 누른 뒤 늦게 뜨는 팝업 때문에 필요하다."""
        def listener(popup):
            self.close_popup_windows()

        self.context.on("page", listener)
        try:
            yield
        finally:
            self.context.remove_listener("page", listener)

    def close_popup_windows(self):
        """이 탭이 새 창으로 띄운 팝업 윈도우를 닫고 원래 윈도우로 포커스를 돌린다."""
        closed = False
        for popup in list(self.context.pages):
            if popup is self.page or popup.is_closed():
                continue
            try:
                if popup.opener() != self.page:
                    continue
                logger.info("홈택스 팝업 윈도우 닫기: %s", popup.url)
                popup.close()
                closed = True
            except Error as error:
                logger.warning("홈택스 팝업 윈도우 닫기 실패: error=%s", error)
        if closed:
            self.page.bring_to_front()

    def close_hometax_popups(self):
        logger.debug("홈택스 팝업 정리")
        self.close_popup_windows()
        for selector in (".occui_bt_close", '.w2popup_window input[type="button"][value="확인"]'):
            for button in self.page.locator(selector).all():
                try:
                    button.click(force=True)
                except Error as error:
                    logger.debug("홈택스 팝업 닫기 생략: %s", error)
