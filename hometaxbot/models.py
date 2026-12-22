import warnings
from dataclasses import dataclass, field
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from io import BytesIO
from typing import List

from hometaxbot.types import HometaxModel


class 홈택스사용자구분코드(Enum):
    개인 = '01'
    개인사업자 = '02'
    법인사업자 = '03'


class 세목코드(Enum):
    """홈택스 공통코드 10031 세목코드 중 전자신고와 그 납부서에 나오는 것. 14는 공통코드 이름이 근로소득세(갑)이지만 신고 세목으로는 원천세다."""
    종합소득세 = '10'
    이자소득세 = '11'
    배당소득세 = '12'
    사업소득세 = '13'
    원천세 = '14'
    근로소득세_을 = '15'
    기타소득세 = '16'
    연금소득세 = '17'
    퇴직소득세 = '21'
    양도소득세 = '22'
    법인세 = '31'
    상속세 = '32'
    증여세 = '33'
    글로벌최저한세 = '37'
    부가세 = '41'
    주세 = '43'
    증권거래세 = '45'
    인지세 = '46'
    개별소비세 = '47'
    종합부동산세 = '57'
    교통에너지환경세 = '59'
    교육세_금융 = '65'
    교육세_보험 = '66'


class 신고구분코드(Enum):
    """전자신고의 신고구분(rtnClCd). 03에는 종합소득세·법인세의 중간예납도 들어간다."""
    확정신고 = '01'
    예정신고 = '03'


class 수임조회구분(Enum):
    """기장대리 수임납세자 조회의 조회구분(afdsCl). 미동의는 수임 중 아직 동의하지 않은 납세자다."""
    수임 = '1'
    해임 = '2'
    미동의 = '3'


class 신고구분상세코드(Enum):
    """전자신고의 신고구분상세(rtnClDetailCd). 이름은 홈택스 신고유형(rtnClDetailNm)과 같다."""
    정기신고 = '01'
    수정신고 = '02'
    기한후신고 = '03'
    경정청구 = '04'


class 부가가치세_신고서종류코드(Enum):
    """부가가치세 전자신고의 신고서종류(stmnKndCd). 이름은 신고서종류 이름의 띄어쓰기·괄호·쉼표를 밑줄로 바꾼 것이고, 원래 이름은 줄마다 주석으로 둔다."""
    부가가치세_예정_간이_신고서 = 'C13'  # 부가가치세 예정(간이)신고서
    부가가치세_확정_간이_신고서 = 'C03'  # 부가가치세 확정(간이)신고서
    부가가치세_예정_일반_1_7월조기_신고서 = 'C15'  # 부가가치세 예정(일반) 1,7월조기 신고서
    부가가치세_예정_일반_2_8월조기_신고서 = 'C16'  # 부가가치세 예정(일반) 2,8월조기 신고서
    부가가치세_예정_일반_신고서 = 'C17'  # 부가가치세 예정(일반) 신고서
    부가가치세_확정_일반_4_10월조기_신고서 = 'C05'  # 부가가치세 확정(일반) 4,10월조기 신고서
    부가가치세_확정_일반_5_11월조기_신고서 = 'C06'  # 부가가치세 확정(일반) 5,11월조기 신고서
    부가가치세_확정_일반_신고서 = 'C07'  # 부가가치세 확정(일반) 신고서


class 법인세_신고서종류코드(Enum):
    """법인세 전자신고의 신고서종류(stmnKndCd). 이름은 신고서종류 이름의 띄어쓰기·괄호·쉼표·마침표를 밑줄로 바꾼 것이고, 원래 이름은 줄마다 주석으로 둔다."""
    법인세_과세표준_및_세액신고서 = 'B01'  # 법인세 과세표준 및 세액신고서
    법인세_간편전자_내국세_농특세_신고서 = 'B03'  # 법인세 간편전자(내국세,농특세) 신고서
    각_연결사업연도의_소득에_대한_법인세_과세표준_및_세액신고서 = 'B04'  # 각 연결사업연도의 소득에 대한 법인세 과세표준 및 세액신고서
    법인세_농어촌특별세_과세표준_및_세액신고서_이자소득비영리법인용 = 'B07'  # 법인세.농어촌특별세 과세표준 및 세액신고서(이자소득비영리법인용)
    법인세_중간예납_신고납부계산서 = 'B09'  # 법인세 중간예납 신고납부계산서
    연결법인_법인세_중간예납_신고납부계산서 = 'B10'  # 연결법인 법인세 중간예납 신고납부계산서


class 종합소득세_신고서종류코드(Enum):
    """종합소득세 전자신고의 신고서종류(stmnKndCd). 이름은 국세청 종합소득세와 종합소득세 중간예납 전자신고 변환파일 수록형식의 신고서종류 이름에서
    띄어쓰기를 밑줄로 바꾼 것이고, 원래 이름은 줄마다 주석으로 둔다."""
    종합소득세_정기확정_신고서 = 'A01'  # 종합소득세 정기확정 신고서
    종합소득세_중간예납신고서 = 'A04'  # 종합소득세 중간예납신고서
    종합소득세_중간예납추계액신고서 = 'A05'  # 종합소득세 중간예납추계액신고서


class 원천징수이행상황신고_신고서종류코드(Enum):
    """원천징수이행상황신고 전자신고의 신고서종류(stmnKndCd). 이름은 홈택스 전자신고 응답의 신고서종류(stmnKndNm)다."""
    원천징수이행상황신고서 = 'F01'


class 양도소득세_신고서종류코드(Enum):
    """양도소득세 전자신고의 신고서종류(stmnKndCd). 이름은 국세청 양도소득세 전자신고 파일설명서(V5.16)의 신고서종류명에서 띄어쓰기·괄호를
    밑줄로 바꾼 것이고, 원래 이름은 줄마다 주석으로 둔다. 같은 설명서의 변경 이력에는 D02가 2017년에 삭제됐다고 적혀 있다."""
    양도소득세_확정신고서 = 'D01'  # 양도소득세 확정신고서
    양도소득세_수시_사전_신고서 = 'D02'  # 양도소득세 수시(사전) 신고서
    양도소득세_예정신고서 = 'D03'  # 양도소득세 예정신고서


class 종합부동산세_신고서종류코드(Enum):
    """종합부동산세 전자신고의 신고서종류(stmnKndCd). 이름은 홈택스 전자신고 응답의 신고서종류(stmnKndNm)에서 띄어쓰기를 밑줄로 바꾼 것이고,
    원래 이름은 주석으로 둔다."""
    종합부동산세_정기_신고서 = 'D31'  # 종합부동산세 정기 신고서


class 상속세_신고서종류코드(Enum):
    """상속세 전자신고의 신고서종류(stmnKndCd). 이름은 국세청 상속세 전자신고 파일설명서(2026년 2월, 홈택스 자료실 2026-10-07 게시)의
    신고서 Head 레코드 신고서종류코드 설명에서 띄어쓰기를 밑줄로 바꾼 것이고, 원래 이름은 주석으로 둔다."""
    상속세_신고서 = 'D11'  # 상속세 신고서


class 증여세_신고서종류코드(Enum):
    """증여세 전자신고의 신고서종류(stmnKndCd). 이름은 국세청 증여세 전자신고 파일설명서(2025년 10월 v2.0, 홈택스 자료실 2026-10-13 게시)의
    신고서 Head 레코드 신고서종류코드 설명에서 띄어쓰기를 밑줄로 바꾼 것이고, 원래 이름은 주석으로 둔다."""
    증여세_기본세율_신고서 = 'D21'  # 증여세 기본세율 신고서



class 개별소비세_신고서종류코드(Enum):
    """개별소비세 전자신고의 신고서종류(stmnKndCd). 이름은 홈택스 전자신고 응답의 신고서종류(stmnKndNm)에서 띄어쓰기를 밑줄로 바꾼 것이고,
    원래 이름은 주석으로 둔다."""
    개별소비세_과세유흥장소_신고서 = 'E04'  # 개별소비세 과세유흥장소 신고서


class 증권거래세_신고서종류코드(Enum):
    """증권거래세 전자신고의 신고서종류(stmnKndCd). 이름은 홈택스 전자신고 응답의 신고서종류(stmnKndNm)에서 띄어쓰기·괄호를 밑줄로 바꾼 것이고,
    원래 이름은 주석으로 둔다."""
    증권거래세_일반_신고서 = 'E33'  # 증권거래세(일반) 신고서


# 전자신고의 신고서종류코드: 세목마다 나눈 신고서종류코드의 합이다. 값은 그 값을 가진 세목의 Enum 멤버로 바꾼다(types.convert_field_type).
신고서종류코드 = (부가가치세_신고서종류코드 | 법인세_신고서종류코드 | 종합소득세_신고서종류코드 | 원천징수이행상황신고_신고서종류코드
           | 양도소득세_신고서종류코드 | 종합부동산세_신고서종류코드 | 상속세_신고서종류코드 | 증여세_신고서종류코드
           | 개별소비세_신고서종류코드 | 증권거래세_신고서종류코드)


@dataclass(kw_only=True)
class 전자신고결과조회_납부서(HometaxModel):
    신고민원ID: str
    세목코드: str
    세목: str
    신고연월: str
    결정구분: str = None
    전자납부발행번호: str = None
    전자납부번호: str = None
    소득세납부금액: Decimal = Decimal(0)
    농어촌특별세납부금액: Decimal = Decimal(0)
    신고서종류코드: str = None
    신고서종류: str = None
    신고구분코드: '신고구분코드' = None
    신고구분상세코드: '신고구분상세코드' = None
    신고구분: str = None
    신고유형: str = None
    과세기간시작일: date = None
    과세기간종료일: date = None
    납부서구성코드: str = None
    data: dict = None

    def __post_init__(self):
        warnings.warn('전자신고결과조회_납부서는 다음 버전에서 제거한다. 전자신고_납부서를 쓴다.',
                      DeprecationWarning, stacklevel=3)
        if (not self.전자납부번호
                and self.신고연월 and self.결정구분 and self.전자납부발행번호):
            self.전자납부번호 = ('0126' + self.신고연월[2:] + self.결정구분
                              + self.세목코드 + self.전자납부발행번호)

    @property
    def 납부금액(self) -> Decimal:
        return ((self.소득세납부금액 or Decimal(0))
                + (self.농어촌특별세납부금액 or Decimal(0)))


@dataclass(kw_only=True)
class 홈택스사용자(HometaxModel):
    납세자번호: str
    납세자명: str
    홈택스ID: str
    홈택스사용자번호: str
    사용자구분: 홈택스사용자구분코드
    휴대전화번호: str
    전자메일주소: str


@dataclass(kw_only=True)
class 납세자(HometaxModel):
    납세자번호: str
    납세자명: str
    휴대전화번호: str = None
    전자메일주소: str = None
    주소: str = None
    사업자구분: 홈택스사용자구분코드 = None

    대표자주민등록번호: str = None
    법인등록번호: str = None
    대표자명: str = None
    업종코드: str = None
    업태: str = None
    종목: str = None
    개업일: date = None
    폐업일: date = None
    사업장소재지: str = None
    사업장전화번호: str = None
    간이과세여부: bool = False


@dataclass(kw_only=True)
class 세무대리인:
    상호: str
    사업자번호: str
    관리번호: str
    사업장소재지: str = None
    대표자성명: str = None
    대표자주민등록번호: str = None
    전화번호: str = None


@dataclass(kw_only=True)
class 세무대리수임정보:
    납세자: 납세자
    세무대리인: 세무대리인 = None
    수임일: date
    동의일: date = None
    해임일: date = None
    정보제공범위: str


@dataclass(kw_only=True)
class 전자신고(HometaxModel):
    """세금신고 > 신고서 조회 메뉴의 전자신고 한 건. 접수번호는 접수증에 찍히는 번호(rcatNo), 신고민원ID(rtnCvaId)는 홈택스 내부 키로 둘 다 신고마다 유일하다."""
    접수번호: str  # 예시: 10620262505000000001, 접수증에는 106-2026-2-505000000001
    신고민원ID: str  # 예시: 202607810000000000000001
    세무서코드: str = None
    세목: 세목코드
    신고서종류: str  # 예시: 원천징수이행상황신고서
    신고서종류코드: '신고서종류코드' = None  # 예시: F01
    신고구분코드: '신고구분코드' = None
    신고구분상세코드: '신고구분상세코드' = None
    신고구분: str  # 예시: 정기(확정)
    신고유형: str  # 예시: 정기신고
    과세연월: str
    과세기간시작일: date = None  # 예시: 20191101
    과세기간종료일: date = None  # 예시: 20191130
    지급연월: str = None
    접수일: date
    접수일시: datetime = None  # 예시: 20191203145924
    접수여부_첨부서류: str = None  # 예시: 정상(1종)
    홈택스ID: str = None
    납세자명: str = None
    납세자번호: str = None
    업종코드: str = None
    과세표준: Decimal  # 예시: 10500000, 원천세는 총지급액
    # 차감납부세액: 홈택스 이름은 본세차감납부예정세액(ogntxSbtrScpmTxamt). 분납하기 전의 신고 세액이고 음수면 환급할 세액이다.
    # 화면 이름: 법인세 접수증 '차감납부할 세액', 종합소득세·양도소득세 접수증 '납부(환급)할 세액',
    # 원천세는 신고서 A99의 '징수세액 소득세등'(가산세 더하기 전, 당월조정환급 빼기 전).
    # 납부금액과의 관계: 법인세·종합소득세는 납부금액 = 차감납부세액 - 분납예정세액,
    # 원천세는 납부금액 = 차감납부세액 + 가산세 - 당월조정환급세액, 그 밖의 세목(부가세 등)은 둘이 같다.
    # 주의: 홈택스 접수증에 '차감납부세액'으로 찍히는 값(법인세·종부세)은 이 필드가 아니라 납부금액(ogntxSbtrPmtTxamt)이다.
    차감납부세액: Decimal
    납부금액: Decimal  # 본세차감납부세액
    농어촌특별세납부금액: Decimal = None  # 농어촌특별세차감납부세액
    가산세: Decimal = None
    분납예정세액: Decimal = None  # 본세분납예정세액
    납부여부: str = None  # Y, N, 낼 세액이 없으면 빈 값
    제출연월: str = None
    환급구분코드: str = None
    민원대리인관계코드: str = None
    부속서류민원ID: str = None  # 신고에 딸린 부속서류(증빙서류) 제출 민원의 ID. 화면 '부속서류 제출여부'가 '여'인 근거. 다른 신고와 잇는 키가 아니다.
    납부서: List['전자신고_납부서'] = field(default_factory=list)
    data: dict = None  # 신고 목록 응답 한 건의 원본


@dataclass(kw_only=True)
class 전자신고_납부서(HometaxModel):
    """전자신고 한 건의 납부 세목·분납 회차별 납부서. 홈택스 납부서(1면 영수증서·2면 납부서)에 찍히는 값을 모두 담는다.

    미수납금액은 전자납부번호 목록의 행에서, 나머지 값은 납부서 출력 응답(ATERMAAA004P01)에서 온다.
    data에는 출력 응답에 pubcRomCmnDVOList[0]의 값을 펼쳐 더해 담는다. 두 곳에 같은 키가 있으면 한쪽만 값이 있고 다른 쪽은 None이라 값이 있는 쪽을 담는다.
    납부기한이 지나면 홈택스가 가상계좌·국세계좌를 주지 않아 가상계좌는 빈 목록, 가상계좌유효기간은 None이다.
    """
    세목: 세목코드
    세목명: str = None  # 예시: 근로소득세(갑)
    귀속연월: str = None  # 납부서의 '연도/기분', 예시: 202610
    납부연월: str  # 전자납부번호에 들어가는 연월, 예시: 202612
    결정구분: str  # 납부번호의 '납부구분'. 1 확정분자납, 2 수시분자납, 4 원천분자납 등(공통코드 10733)
    전자납부발행번호: str  # 예시: 12345678
    전자납부번호: str = field(init=False)  # 0126 + 납부연월(YYMM) + 결정구분 + 세목 + 전자납부발행번호, 19자리
    상호: str = None
    성명: str = None  # 개인사업자의 대표자 성명, 납부서에 '(성명)'으로 찍힌다. 법인은 빈 값
    사업자등록번호: str = None  # 예시: 123-45-67890
    주소: str = None  # 납부서에 두 줄로 찍히고 줄바꿈(\n)이 들어 있다
    세무서명: str = None  # 예시: 성동, 납부서에는 '성동 세무서'
    세무서코드: str = None
    세무서계좌번호: str = None  # 수입징수관서 계좌번호, 예시: 011905
    회계연도: str = None
    본세: Decimal = Decimal(0)
    교육세: Decimal = Decimal(0)  # 납부서의 '교육/방위세'
    농어촌특별세: Decimal = Decimal(0)
    가산금: Decimal = Decimal(0)
    납부금액: Decimal = Decimal(0)  # 납부서의 '계' = 본세 + 교육세 + 농어촌특별세 + 가산금
    미수납금액: Decimal = Decimal(0)  # 이 납부서 회차에서 아직 내지 않은 본세 + 교육세 + 농어촌특별세. 일부를 냈어도 납부금액은 줄지 않는다
    납부기한: date = None
    가상계좌: List[tuple] = field(default_factory=list)  # (은행명, 계좌번호), 납부서 순서대로 국세계좌·국민·기업·신한·우리·하나
    가상계좌유효기간: date = None
    QR: str = None  # 납부서 QR 코드에 든 문자열
    data: dict = None

    def __post_init__(self):
        self.전자납부번호 = '0126' + self.납부연월[2:] + self.결정구분 + self.세목.value + self.전자납부발행번호


@dataclass(kw_only=True)
class 전자신고결과조회(HometaxModel):
    접수번호: str
    신고민원ID: str
    세무서코드: str = None
    세목코드: 세목코드
    신고서종류: str # 예시: 원천징수이행상황신고서
    신고서종류코드: str = None  # 예시: F01
    신고구분코드: '신고구분코드' = None
    신고구분상세코드: '신고구분상세코드' = None
    신고구분: str  # 예시: 정기(확정)
    신고유형: str  # 예시: 정기신고
    과세연월: str
    과세기간시작일: date = None  # 예시: 20191101
    과세기간종료일: date = None  # 예시: 20191130
    지급연월: str = None
    접수일: date
    접수일시: datetime = None  # 예시: 20191203145924
    접수여부_첨부서류: str = None  # 예시: 정상(1종)
    홈택스ID: str = None
    납세자명: str = None
    납세자번호: str = None
    업종코드: str = None
    공급가액: Decimal  # 예시: 10500000
    금액: Decimal
    납부금액: Decimal
    납부기한: date = None
    납부서: List[전자신고결과조회_납부서] = field(default_factory=list)
    data: dict = None

    def __post_init__(self):
        warnings.warn('전자신고결과조회는 다음 버전에서 제거한다. 전자신고를 쓴다.',
                      DeprecationWarning, stacklevel=3)
        if not self.납부기한:
            self.납부기한 = self.납부기한_식별()

    def 납부기한_식별(self) -> date:
        """정기신고의 법정 납부기한을 국세기본법상 기한 특례까지 반영해 반환한다.

        수정신고·기한후신고, 개별 납부기한 연장과 분납은 이 모델의
        정보만으로 확정할 수 없으므로 계산하지 않는다.
        """
        report_type = ' '.join(filter(None, (self.신고구분, self.신고유형, self.신고서종류)))
        if '수정' in report_type or '기한후' in report_type:
            return None

        if self.세목코드 == 세목코드.원천세:
            year_month = self.지급연월 or self.과세연월
            if not year_month or len(year_month) < 6:
                return None
            year, month = int(year_month[:4]), int(year_month[4:6])
            if '반기' in report_type:
                deadline = date(year if month <= 6 else year + 1, 7 if month <= 6 else 1, 10)
            else:
                deadline = date(year + (month == 12), month % 12 + 1, 10)
        elif self.세목코드 == 세목코드.부가세:
            if not self.과세기간종료일:
                return None
            period_end = self.과세기간종료일
            deadline = date(period_end.year + (period_end.month == 12), period_end.month % 12 + 1, 25)
        elif self.세목코드 == 세목코드.법인세:
            if not self.과세기간종료일:
                return None
            period_end = self.과세기간종료일
            month = period_end.month + 3
            year = period_end.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            deadline = date(year, month, monthrange(year, month)[1])
        elif self.세목코드 == 세목코드.종합소득세:
            if not self.과세기간종료일:
                return None
            period_end = self.과세기간종료일
            deadline = date(period_end.year + 1, 6 if '성실신고' in report_type else 5,
                            30 if '성실신고' in report_type else 31)
        else:
            return None

        from hometaxbot.tax_schedule import 세무일정

        schedules = [schedule for schedule in 세무일정(self, deadline.year)
                     if deadline <= schedule['begin'] <= deadline + timedelta(days=10)]
        if not schedules:
            return None
        return min(schedule['begin'] for schedule in schedules)

    @property
    def 세목(self) -> 세목코드:
        return self.세목코드


@dataclass(kw_only=True)
class 납부내역(HometaxModel):
    세무서코드: str
    세무서명: str
    납부일: date
    금액: Decimal
    전자납부발행번호: str
    세목: str
    세목코드: str
    결정구분: str = None
    신고연월: str = None
    전자납부번호: str = None

    def __post_init__(self):
        if not self.전자납부번호:
            self.전자납부번호 = '0126' + self.신고연월[2:] + self.결정구분 + self.세목코드 + self.전자납부발행번호


@dataclass(kw_only=True)
class 환급금조회(HometaxModel):
    환급번호: str
    세무서코드: str
    세무서명: str
    세목: str
    세목코드: str
    환급결정일: date
    최종변경일시: datetime
    귀속연월: date
    금액: Decimal


class 세금계산서분류(Enum):
    세금계산서 = '01'
    수정세금계산서 = '02'
    계산서 = '03'
    수정계산서 = '04'


class 세금계산서종류(Enum):
    일반 = '01'
    영세율 = '02'
    위수탁 = '03'
    수입 = '04'
    영세율위수탁 = '05'
    수입납부유예 = '06'


@dataclass(kw_only=True)
class 세금계산서(HometaxModel):
    승인번호: str
    전송일자: date  # 세금계산서 XML에는 포함되어 있지 않는 필드로 홈택스 시스템에서만 제공한다.
    작성일자: date
    세금계산서분류: 세금계산서분류
    세금계산서종류: 세금계산서종류
    영수청구코드: str
    수정코드: str = None
    당초승인번호: str = None
    비고: str = None
    수입문서참조: '수입문서' = None

    공급자: 납세자
    공급자연락처: '연락처'
    공급받는자: 납세자
    공급받는자연락처: '연락처'
    공급받는자연락처2: '연락처' = None
    위수탁자: 납세자 = None
    위수탁자연락처: '연락처' = None

    결제방법코드: str
    결제금액: Decimal
    공급가액: Decimal
    세액: Decimal
    총금액: Decimal

    품목: List['세금계산서품목']


@dataclass(kw_only=True)
class 수입문서(HometaxModel):
    신고번호: str
    일괄발급시작일: date
    일괄발급종료일: date
    총건: int


@dataclass(kw_only=True)
class 연락처(HometaxModel):
    부서명: str
    이름: str
    전화번호: str
    이메일: str


@dataclass(kw_only=True)
class 세금계산서품목(HometaxModel):
    일련번호: int
    공급일자: date
    품목명: str
    규격: str = None
    비고: str = None
    수량: Decimal = None # `-` 허용. 단위는 attribute로 들어간다.
    단가: Decimal  # 소수점 2자리까지 표현. `-` 허용
    공급가액: Decimal  # 원단위까지. `-` 허용
    세액: Decimal


@dataclass(kw_only=True)
class 카드매입(HometaxModel):
    거래일시: datetime
    카드번호: str
    승인번호: str
    카드사: str
    공급가액: Decimal
    부가세: Decimal
    봉사료: Decimal
    총금액: Decimal
    가맹점: 납세자
    가맹점유형: str
    공제여부: str
    비고: str


@dataclass(kw_only=True)
class 현금영수증(HometaxModel):
    거래일시: datetime
    매출매입: str
    승인번호: str
    승인구분: str
    발행구분: str = None
    발급수단: str
    거래구분: str = None
    공급가액: Decimal
    부가세: Decimal
    봉사료: Decimal
    총금액: Decimal
    매입자명: str = None
    가맹점: 납세자
    공제여부: bool = None


@dataclass(kw_only=True)
class 카드매출월간집계(HometaxModel):
    거래연월: date
    거래건수: int
    합계금액: Decimal
    매입처명: str


@dataclass(kw_only=True)
class 체납내역:
    잔여납부세액: Decimal  # 3470280
    납세자번호: str  # 129-86-67290
    과세기간_세목: str  # 2018년2기분 부가가치세
    감액세액: Decimal  # 0
    납세자명: str  # 주식회사 이콜레모
    고지세액: Decimal   # 3119410
    일부납부세액: Decimal  # 0
    전자납부번호: str   # 0126-1903-5-41-11168940
    납부URL: str = None
    상태: str  # 미납
    세목명: str  # 부가가치세
    세목코드: str  # 41


@dataclass(kw_only=True)
class 고지내역(HometaxModel):
    """국세 고지 한 건. 두 곳의 응답에서 만든다.

    - My홈택스 > 고지 (ATXPPBAA001R11, reports.고지내역): 납세자 본인의 고지. 예정고지도 고지서유형이 '일반고지'로 온다.
    - 세무대리 공통 > 부가가치세 예정고지(부과) 세액조회 (ATERNAAA801R01): 세무대리인이 수임 고객사의 지금 살아 있는 부가가치세 예정고지를 본다.
      과세기간·귀속연도·신고구분코드·사업자유형·세무서명·담당자전화번호·가상계좌·등록일시는 이 조회에만 있다.

    전자납부번호는 0126 + 납부연월(YYMM) + 결정구분 + 세목 + 전자납부발행번호 19자리이고, 두 응답이 하이픈을 넣어 주는 것을 빼고 담는다
    (납부내역·전자신고_납부서와 같은 형식). 예정고지는 결정구분이 7이다. 전자납부번호는 납세자 안에서만 유일하고 서로 다른 납세자의 납부가
    같은 번호일 수 있으며, 전자신고의 접수번호와는 다른 번호다. 납세자번호도 하이픈 없이 담는다.
    """
    전자납부번호: str  # 예시: 0126261074112345678, 응답은 0126-2610-7-41-12345678
    고지번호: str = None  # 부과결정ID, My홈택스만. 예시: 100000000047718675
    세목: 세목코드
    납세자번호: str  # 예시: 1234567890
    납세자명: str  # 상호
    고지세액: Decimal  # 예정고지 조회에서는 예정고지(부과)세액
    납부기한: date  # 예시: 20261031, My홈택스는 2026-10-31
    # 예정고지 세액조회에만 있다.
    과세기간: str = None  # 예시: 2026년 2기
    귀속연도: str = None  # 예시: 2026
    신고구분코드: '신고구분코드' = None  # 예정고지는 03(예정신고)
    사업자유형: str = None  # 예시: 법인
    세무서명: str = None  # 관할서, 예시: 제주
    담당자전화번호: str = None
    가상계좌: List[tuple] = field(default_factory=list)  # (은행명, 계좌번호), 응답의 은행명1~6·가상계좌번호1~6 중 계좌가 있는 것
    등록일시: datetime = None  # 최초등록일시, 예시: 20260930000656
    # My홈택스 고지에만 있다.
    과세기간_세목: str = None  # 예시: 2019년2기분 부가가치세
    고지송달일: date = None
    고지서유형: str = None  # 예시: 일반고지
    납부여부: str = None  # 예시: 미납, 완납
    납부할세액: Decimal = None
    감액세액: Decimal = None
    분납_연부연납세액: Decimal = None
    납부의무종결사유: str = None  # 예시: 해당없음
    납부URL: str = None
    data: dict = None

    def __post_init__(self):
        self.전자납부번호 = self.전자납부번호.replace('-', '')
        self.납세자번호 = self.납세자번호.replace('-', '')


@dataclass(kw_only=True)
class 사업장현황신고(HometaxModel):
    """사업장현황신고·자료 제출내역(UTERNAAZ11, ATESFAAA002R03)의 사업장현황신고 한 건. 부가가치세 면세 개인사업자가 사업장마다 다음 해 2월 10일까지 낸다.

    전자신고 조회 메뉴에는 나오지 않고, 이 응답에는 전자신고의 세목·신고구분·신고서종류코드가 없다. 무엇인지는 서식코드로 가린다.
    납세자번호는 하이픈 없이 담는다. 사업자번호가 없는 사람의 제출은 뒤를 가린 주민등록번호다.
    """
    접수번호: str  # 예시: 10820260210123456789
    신고민원ID: str  # cvaId, 예시: 202607810000000000000001
    접수일시: datetime  # 예시: 20260210193432
    서식코드: str  # 예시: C102400
    자료종류: str  # 예시: 사업장현황신고서
    과세시작연월: str  # 예시: 202501, 그 해에 개업한 곳은 1월이 아닐 수 있다(202507)
    납세자번호: str  # 예시: 1234567890
    납세자명: str
    신고구분상세코드: '신고구분상세코드' = None  # 칸은 있으나 2025~2026년 제출 186건이 모두 비어 있었다.
    처리상태: str = None  # 예시: 접수완료
    홈택스ID: str = None
    data: dict = None

    def __post_init__(self):
        self.납세자번호 = self.납세자번호.replace('-', '')


@dataclass(kw_only=True)
class 전자신고_신고서_납부서(HometaxModel):
    납세자: 납세자
    # 신고내역: 전자신고결과조회
    신고서_data: dict
    납부내역: 납부내역
    납부서_pdf: BytesIO


@dataclass(kw_only=True)
class 원천세_세부항목(HometaxModel):
    항목코드: str  # 예: A01
    항목명: str  # 예: 근로소득
    세부항목: str = None  # 예: 간이세액
    인원: int = None
    총지급액: Decimal = None
    소득세등: Decimal = None
    농특세: Decimal = None
    가산세: Decimal = None
    당월조정환급세액: Decimal = None
    납부세액_소득세등: Decimal = None
    납부세액_농특세: Decimal = None
