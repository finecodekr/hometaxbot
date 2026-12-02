import json
from pathlib import Path
from typing import List

import typer

from hometaxbot.crypto import load_cert, open_files
from hometaxbot.scraper import HometaxScraper

app = typer.Typer()


@app.command()
def certinfo(cert: List[str], cert_password):
    with open_files(cert) as files:
        sign = load_cert(files, cert_password)
        print('cert_class:', sign.cert_class(), '/ cn:', sign.cn(), '/ serialnum:', sign.serialnum())


scrape = typer.Typer()


@app.command()
def register_cert(registration_no, cert: List[str] = None, cert_password=None):
    scraper = HometaxScraper()
    res = scraper.register_cert(registration_no, cert, cert_password)
    print(res)


@app.command()
def login(account_file: Path, cdp_port: int = 9223, user_data_dir: Path = None, headless: bool = False):
    """브라우저를 CDP로 띄워 홈택스에 로그인한다. 명령이 끝나도 브라우저는 남는다.

    ACCOUNT_FILE은 인증정보를 담은 JSON 파일이다. 아래 내용으로 만들고, 로그인 방법에 필요한 항목만 남긴다.

    \b
    {
      "certificate": "인증서.pfx",
      "cert_password": "인증서 비밀번호",
      "cta_admin_no": "세무대리인 관리번호",
      "cta_password": "세무대리인 비밀번호",
      "username": "부서사용자 아이디",
      "password": "부서사용자 비밀번호"
    }

    \b
    인증서 로그인: certificate, cert_password
    세무대리인 로그인: 위 둘과 cta_admin_no, cta_password
    부서사용자 로그인: 여섯 항목 모두

    certificate에는 pfx/p12 파일, ["signCert.der", "signPri.key"] 같은 파일 목록, 또는 그 둘이 든 폴더를 쓴다.
    """
    # patchright는 선택 의존성이라 이 명령에서만 불러온다.
    from hometaxbot.browser import HometaxBrowser

    account = json.loads(account_file.read_bytes())
    with HometaxBrowser(headless, cdp_port=cdp_port, user_data_dir=user_data_dir) as bot:
        if not bot.is_logged_in():
            if account.get('username'):
                bot.login_as_tax_agent_sub_account(account['username'], account['password'],
                                                   account['certificate'], account['cert_password'],
                                                   account['cta_admin_no'], account['cta_password'])
            else:
                bot.login_with_certificate(account['certificate'], account['cert_password'])
                if account.get('cta_admin_no'):
                    bot.login_as_tax_agent(account['cta_admin_no'], account['cta_password'])
        print('홈택스 로그인 완료:', bot.cdp_url())


if __name__ == "__main__":
    app()