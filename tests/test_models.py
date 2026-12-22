import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from hometaxbot.models import (고지내역, 법인세_신고서종류코드, 부가가치세_신고서종류코드, 사업장현황신고, 세목코드, 신고구분코드, 양도소득세_신고서종류코드,
                               원천징수이행상황신고_신고서종류코드, 전자신고, 전자신고_납부서, 전자신고결과조회, 종합부동산세_신고서종류코드,
                               상속세_신고서종류코드, 종합소득세_신고서종류코드, 증여세_신고서종류코드, 개별소비세_신고서종류코드,
                               증권거래세_신고서종류코드)
from hometaxbot.scraper import model_from_hometax_json, taxagent


class TestModels(unittest.TestCase):
    def test_전자신고_납부서_전자납부번호(self):
        payment = 전자신고_납부서(
            납부연월='202606',
            결정구분='4',
            세목='14',
            전자납부발행번호='12345678',
        )

        self.assertEqual('0126260641412345678', payment.전자납부번호)

    def test_전자신고_신고서종류코드(self):
        """신고서종류코드는 그 값을 가진 세목의 Enum 멤버가 되고, 어느 세목에도 없는 값이면 KeyError다."""
        def report(신고서종류코드):
            return 전자신고(접수번호='receipt', 신고민원ID='cva', 세목='41', 신고서종류='', 신고서종류코드=신고서종류코드, 신고구분='',
                        신고유형='', 과세연월='202607', 접수일='20261026', 과세표준=0, 차감납부세액=0, 납부금액=0)

        self.assertEqual([부가가치세_신고서종류코드.부가가치세_확정_일반_4_10월조기_신고서, 원천징수이행상황신고_신고서종류코드.원천징수이행상황신고서,
                          양도소득세_신고서종류코드.양도소득세_예정신고서, 종합부동산세_신고서종류코드.종합부동산세_정기_신고서,
                          상속세_신고서종류코드.상속세_신고서, 증여세_신고서종류코드.증여세_기본세율_신고서,
                          개별소비세_신고서종류코드.개별소비세_과세유흥장소_신고서, 법인세_신고서종류코드.법인세_간편전자_내국세_농특세_신고서,
                          종합소득세_신고서종류코드.종합소득세_중간예납신고서, 종합소득세_신고서종류코드.종합소득세_중간예납추계액신고서,
                          증권거래세_신고서종류코드.증권거래세_일반_신고서, None],
                         [report(code).신고서종류코드
                          for code in ['C05', 'F01', 'D03', 'D31', 'D11', 'D21', 'E04', 'B03', 'A04', 'A05', 'E33', None]])
        with self.assertRaises(KeyError):
            report('X99')

    @patch('hometaxbot.tax_schedule.세무일정')
    def test_전자신고결과조회_납부기한(self, schedules):
        cases = [
            (세목코드.원천세, '202607', None, '원천징수이행상황신고서', date(2026, 8, 10)),
            (세목코드.부가세, '202507', date(2025, 12, 31), '부가가치세 확정 신고서', date(2026, 1, 26)),
            (세목코드.법인세, '202512', date(2025, 12, 31), '법인세 정기확정 신고서', date(2026, 3, 31)),
            (세목코드.종합소득세, '202512', date(2025, 12, 31), '종합소득세 신고서', date(2026, 6, 1)),
        ]
        schedules.side_effect = [[{'begin': case[-1]}] for case in cases]
        for tax_code, tax_month, period_end, form_name, expected in cases:
            with self.subTest(tax_code=tax_code):
                report = 전자신고결과조회(
                    접수번호='receipt', 신고민원ID='cva', 세목코드=tax_code, 신고서종류=form_name,
                    신고구분='정기(확정)', 신고유형='정기신고', 과세연월=tax_month,
                    과세기간종료일=period_end, 접수일=date(2026, 1, 1),
                    공급가액=Decimal(0), 금액=Decimal(0), 납부금액=Decimal(0),
                )
                self.assertEqual(expected, report.납부기한)

    def test_고지내역_두_출처(self):
        """My홈택스 고지와 세무대리인 예정고지 세액조회 응답이 같은 고지내역이 되고, 전자납부번호·납세자번호는 하이픈 없이 맞춘다."""
        my = model_from_hometax_json(고지내역, {
            'itrfCd': '41', 'itrfNm': '부가가치세', 'elctPmtNo': '0126-2604-7-41-12345678', 'lvyDcsId': '100000000000000001',
            'txprDscmNo': '123-45-67890', 'txprNm': '테스트상사', 'ntfTxamt': '1000000', 'pmtDt': '2026-04-27',
            'ntcpDlvDt': '', 'pmtYn': '완납', 'ntcpType': '일반고지', 'pmtSchuTxamt': '0', 'rdcTxamt': '',
            'iprdYirdAmt': '0', 'txnrmHt': '2026년1기분 부가가치세', 'restxImrpId': None})
        # 홈택스가 빈 값으로 준 날짜·금액('')은 None이다.
        self.assertEqual(('0126260474112345678', 세목코드.부가세, '1234567890', Decimal(1000000), date(2026, 4, 27),
                          None, None, '일반고지', '100000000000000001'),
                         (my.전자납부번호, my.세목, my.납세자번호, my.고지세액, my.납부기한, my.고지송달일, my.감액세액, my.고지서유형,
                          my.고지번호))
        self.assertIsNone(my.data['restxImrpId'])

        row = {'txnrmYm': '2026년 2기', 'bmanType': '법인', 'bmanClCd': '05', 'itrfCd': '41', 'rtnClCd': '03', 'attrYr': '2026',
               'schuNtfPmtDdt': '20261031', 'frsRgtDtm': '20260930000656', 'schuNftam': 2500000,
               'elctPmtNo': '0126-2610-7-41-87654321', 'elctPmtPblNo': '87654321', 'txprDscmNo': '1234567890',
               'tnmNm': '테스트상사', 'txofNm': '제주', 'telno': '0647200000', 'vrtAccno1': '11111111111111'}
        notice = model_from_hometax_json(고지내역, row, 가상계좌=[('국민은행', '11111111111111')])
        self.assertEqual(('0126261074187654321', 세목코드.부가세, '1234567890', Decimal(2500000), date(2026, 10, 31), '2026년 2기',
                          '2026', 신고구분코드.예정신고, '법인', '제주', '0647200000',
                          datetime(2026, 9, 30, 0, 6, 56, tzinfo=ZoneInfo('Asia/Seoul')), [('국민은행', '11111111111111')]),
                         (notice.전자납부번호, notice.세목, notice.납세자번호, notice.고지세액, notice.납부기한, notice.과세기간,
                          notice.귀속연도, notice.신고구분코드, notice.사업자유형, notice.세무서명, notice.담당자전화번호, notice.등록일시,
                          notice.가상계좌))
        self.assertEqual((None, None, row), (notice.고지번호, notice.고지서유형, notice.data))

    def test_사업장현황신고(self):
        """제출내역 한 줄에서 접수번호·서식코드·귀속연도를 담고, 납세자번호는 하이픈 없이 맞춘다."""
        report = model_from_hometax_json(사업장현황신고, {
            'rcatNo': '10820260210123456789', 'cvaId': '202607810000000000000001', 'rcatDtm': '20260210193432', 'mateKndCd': 'D0072',
            'mateKndNm': '사업장현황신고서', 'frmlCd': 'C102400', 'txnrmStrtYm': '202507', 'txprDscmNoEncCntn': '123-45-67890',
            'txprNm': '테스트학원', 'userId': 'tester', 'cvaTrtStatCd': '04', 'cvaTrtStatNm': '접수완료', 'rtnClDetailCd': None})
        self.assertEqual(('10820260210123456789', 'C102400', '202507', '1234567890', '접수완료', None,
                          datetime(2026, 2, 10, 19, 34, 32, tzinfo=ZoneInfo('Asia/Seoul'))),
                         (report.접수번호, report.서식코드, report.과세시작연월, report.납세자번호, report.처리상태, report.신고구분상세코드,
                          report.접수일시))
        self.assertEqual('D0072', report.data['mateKndCd'])

    def test_수임납세자_개업일(self):
        """수임 목록의 개업일을 납세자에 담는다. 사업자가 아닌 개인은 개업일이 비어 있다."""
        scraper = MagicMock()
        row = {'bsno': '1234567890', 'tnmNm': '테스트학원', 'telnoEncCntn': None, 'emlAdrEncCntn': None, 'txprNm': '홍길동', 'resno': '800101*******',
               'afaDt': '20260101', 'agrDt': '20260102', 'dsmsDt': None}
        scraper.paginate_action_json.return_value = [row | {'ofbDt': '20250701'}, row | {'bsno': None, 'tnmNm': None, 'ofbDt': None}]
        self.assertEqual([date(2025, 7, 1), None], [수임정보.납세자.개업일 for 수임정보 in taxagent.수임납세자(scraper)])
