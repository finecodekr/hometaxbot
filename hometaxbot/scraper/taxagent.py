"""
홈택스에 세무대리인으로 로그인했을 때 보이는 메뉴에서 스크래핑하는 기능들.
"""
from datetime import date

from hometaxbot import models
from hometaxbot.scraper import HometaxScraper


def 수임납세자(scraper: HometaxScraper, begin: date = None, end: date = None,
              조회구분: models.수임조회구분 = models.수임조회구분.수임, 납세자번호: str = '', page_size: int = None):
    """기장대리 수임납세자 조회 목록을 수임일 최신순으로 돌려준다. 납세자번호를 주면 그 납세자만 조회한다.
    목록을 끝까지 받을 때는 page_size를 크게(예: 1000) 주면 요청 수가 준다.

    수임일 기간(begin, end)은 수임이 1만 건 이상인 세무대리인에게만 적용된다. 그보다 적으면 홈택스가 기간을 무시하고 전부 준다.
    """
    scraper.session.get('https://hometax.go.kr/websquare/websquare.html?w2xPath=/ui/pp/index_pp.xml&tmIdx=48&tm2lIdx=4804000000&tm3lIdx=4804040000')

    scraper.request_permission(screen_id='index_pp')

    res = scraper.request_action_json('ATXPPCBA001R17', 'index_pp', json={
        "cncClCd": "01",
        "srvcClCd": "01",
        "menuHtrnId": "4800000000",
        "ntplAthYn": "N",
        "ntplBmanAthYn": "N",
        "crpBmanAthYn": "Y",
        "txaaYn": "Y",
        "cshptMrntYn": "",
        "pubcUserNo": scraper.pubcUserNo,
        "dprtUserYn": "N",
        "athCd": "Y",
        "menuId": "",
        "prevMenuId": "",
        "menuTtl": ""
    })
    res = scraper.session.post('https://hometax.go.kr/userAthEvtxMenuUtil', data={'type': 6})
    res = scraper.request_action_json('ATXPPCBA001R019', 'index_pp', json={
        'scrnId': "4804040000", 'pageInfoVO': {'totalCount': "0", 'pageSize': "10", 'pageNum': "1"}
    })
    res = scraper.request_action_json('ATXPPCBA001R020', 'index_pp', json={
        'scrnId': "4804040000", 'pageInfoVO': {'totalCount': "0", 'pageSize': "10", 'pageNum': "1"}
    })
    res = scraper.request_action_json('ATXPPAAA001R037', 'index_pp', json={"ttxppal032DVO":{"menuId":""}})

    scraper.request_permission('teht', 'UTEABHAA03')
    for item in scraper.paginate_action_json('ATEABHAA001R01' if 납세자번호 else 'ATEABHAA001R10', 'UTEABHAA03', json={
        "afaDtChnfTrgtYn": "",
        "afaEndDt": end.strftime("%Y%m%d") if end else "",
        "afaStrtDt": begin.strftime("%Y%m%d") if begin else "",
        "afdsCl": 조회구분.value,
        "excelPageNum": "",
        "excelPageSize": "",
        "excelYn": "N",
        "flag": "",
        "txaaAdmNo": scraper.cta_admin_no,
        "txprDscmNoEncCntn": 납세자번호
    }, subdomain='teht', page_size=page_size):
        yield models.세무대리수임정보(
            납세자=models.납세자(
                납세자번호=item['bsno'],
                납세자명=item['tnmNm'],
                휴대전화번호=item['telnoEncCntn'],
                전자메일주소=item['emlAdrEncCntn'],
                대표자명=item['txprNm'],
                대표자주민등록번호=item['resno']
            ),
            수임일=item['afaDt'],
            동의일=item['agrDt'],
            해임일=item['dsmsDt'],
            정보제공범위=''
        )
