"""Generate a real A4 guide and <=10-slide draft PDF, no fake public URL.
Run: .venv-tools/bin/python scripts/generate_submission_docs.py
Dependencies: reportlab, pypdf. Uses host DejaVu font (no downloaded assets).
"""
from html import escape
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission"
INK = colors.HexColor("#14233b")
PINK = colors.HexColor("#a50064")
MUTED = colors.HexColor("#526078")


def setup():
    for name, file in (("Before", "DejaVuSans.ttf"), ("BeforeBold", "DejaVuSans-Bold.ttf")):
        path = Path("/usr/share/fonts/TTF") / file
        if not path.exists():
            raise SystemExit("Install DejaVu fonts or adapt font path; Vietnamese requires Unicode font.")
        pdfmetrics.registerFont(TTFont(name, str(path)))
    OUT.mkdir(exist_ok=True)


def paragraph(c, text, x, y, width, size=10, color=INK, leading=None, bold=False):
    style = ParagraphStyle("Before", fontName="BeforeBold" if bold else "Before", fontSize=size, leading=leading or size*1.45, textColor=color, alignment=TA_LEFT)
    p = Paragraph(escape(text).replace("\n", "<br/>"), style)
    _, height = p.wrap(width, 2000)
    p.drawOn(c, x, y-height)
    return y-height


def guide():
    c = canvas.Canvas(str(OUT / "BEFORE_User_Guide_A4.pdf"), pagesize=A4)
    c.setTitle("BEFORE — Hướng dẫn một trang (bản chờ triển khai)")
    width, height = A4
    c.setFillColor(INK); c.rect(0, height-130, width, 130, fill=1, stroke=0)
    paragraph(c, "BEFORE", 38, height-32, width-76, 28, colors.white, bold=True)
    paragraph(c, "Nhận ra dấu hiệu lừa đảo trước khi chuyển tiền.", 38, height-77, width-76, 12, colors.white)
    y = height-150
    y = paragraph(c, "BẢN HƯỚNG DẪN CHỜ TRIỂN KHAI CÔNG KHAI", 38, y, width-76, 11, PINK, bold=True)-10
    y = paragraph(c, "URL công khai: CHƯA CÓ — chưa triển khai/kiểm chứng. Bản chạy cục bộ: http://127.0.0.1:3000 sau khi chủ dự án khởi động. Không cần đăng nhập. Chế độ AI thực tế được ghi rõ trên giao diện.", 38, y, width-76, 9)-18
    for title, text in [
        ("1. Chọn nội dung", "Mở mục Ví dụ hoặc Phân tích. Dán hội thoại tiếng Việt, hoặc tải 1–5 ảnh PNG/JPEG/WebP. Các ví dụ đều hư cấu. Kiểm tra thứ tự ảnh và sửa chữ nhận dạng trước khi tiếp tục."),
        ("2. Đồng ý và phân tích", "Đọc thông báo xử lý dữ liệu. Chỉ nội dung bạn chọn mới được gửi phân tích; provider AI bên ngoài chỉ dùng khi đã cấu hình. Nếu model không sẵn sàng, app ghi rõ phân tích giới hạn bằng quy tắc."),
        ("3. Đọc bằng chứng, rồi xác minh", "Xem mức lo ngại, dòng thời gian và nhấp trích dẫn để tới tin nhắn gốc. Ưu tiên dừng và tự tìm kênh chính thức để xác minh. QR chỉ được giải mã, không chuyển tiền, không tự mở liên kết."),
    ]:
        y = paragraph(c, title, 38, y, width-76, 11, INK, bold=True)-5
        y = paragraph(c, text, 38, y, width-76, 9)-15
    y = paragraph(c, "Ba ví dụ nên thử", 38, y, width-76, 11, INK, bold=True)-5
    y = paragraph(c, "• Việc nhẹ, cần nạp tiền trước? — dấu hiệu gây áp lực tăng dần.\n• Chuyển tiền gấp trong gia đình — ngữ cảnh nhất quán, không tự gán nguy cơ cao.\n• Đặt cọc phòng — thiếu thông tin, cần xác minh thêm.", 38, y, width-76, 9)-15
    y = paragraph(c, "Quyền riêng tư và giới hạn", 38, y, width-76, 11, INK, bold=True)-5
    y = paragraph(c, "BEFORE không lưu lịch sử hội thoại mặc định. Kết quả ở bộ nhớ phiên trình duyệt; dùng Xóa để bỏ nội dung/ảnh/kết quả. Xóa tại BEFORE không xóa dữ liệu đã gửi cho nhà cung cấp AI. Không chia sẻ OTP, mật khẩu hoặc thông tin không cần thiết. Đây là hỗ trợ thông tin, không phải kết luận phạm pháp hay bảo đảm giao dịch an toàn. Không liên kết chính thức với MoMo/ngân hàng.", 38, y, width-76, 8.5)-12
    paragraph(c, "Liên hệ chủ dự án: CHƯA ĐIỀN — chủ tài khoản bổ sung trước khi nộp.\nTình trạng: tài liệu nháp phục vụ bản chạy thật; chưa hoàn tất tiêu chí sản phẩm công khai.", 38, y, width-76, 8, MUTED)
    c.showPage(); c.save()
    assert len(PdfReader(OUT / "BEFORE_User_Guide_A4.pdf").pages) == 1


def deck():
    metrics_path = ROOT / "evaluation/results.json"
    metric_text = "Chưa có kết quả đánh giá được chạy; không công bố chỉ số giả."
    if metrics_path.exists():
        r = json.loads(metrics_path.read_text())
        m = r["methods"]["B2_grounded_rules_fallback"]["all"]
        metric_text = f"Kiểm thử lặp n={m['count']}; high-concern precision={m['precision']:.3f}, recall={m['recall']:.3f}, F1={m['f1']:.3f}. Ca mơ hồ được từ chối kết luận: {m['ambiguous_abstention_rate']:.1%}. Grounding: {r['grounding']['exact_grounded_items']}/{r['grounding']['quoted_items']}. Chỉ quy tắc trên dữ liệu hư cấu; không phải đánh giá độc lập hay hiệu quả AI thực tế."
    slides = [
        ("Nhìn ra sự thao túng trước khi chuyển tiền.", ["BEFORE — trợ lý kiểm tra hội thoại tiếng Việt.", "Độc lập với MoMo và ngân hàng. Không thực hiện chuyển tiền.", "BẢN NHÁP: live AI và URL công khai chưa được kiểm chứng."]),
        ("Đừng chỉ đọc tin nhắn cuối.", ["Dấu hiệu có thể xuất hiện qua nhiều lượt: lời hứa → yêu cầu đóng tiền → áp lực.", "Mục tiêu: giúp người dùng hiểu điều cần xác minh trước hành động nhạy cảm.", "Không có số liệu thị trường hoặc thiệt hại chưa kiểm chứng."]),
        ("Cảnh báo phải giải thích được.", ["Không chỉ trả lời “lừa đảo / không lừa đảo”.", "Cần câu gốc, thời điểm xuất hiện và điều còn thiếu.", "Mức độ có thể nghiêm trọng dù chưa đủ căn cứ kết luận ý định của người gửi."]),
        ("Một luồng sử dụng gọn.", ["1. Chọn ví dụ hư cấu hoặc dán hội thoại / tải ảnh.", "2. Kiểm tra thứ tự, sửa chữ và đồng ý xử lý.", "3. Xem bằng chứng và tự xác minh qua kênh chính thức."]),
        ("Sản phẩm đang chạy, không phải mockup.", ["Ảnh chụp thật được đính kèm nếu browser smoke đã tạo artifact.", "Giao diện ghi rõ chế độ quy tắc giới hạn khi chưa có model.", "Không trình bày bản localhost như một sản phẩm công khai."]),
        ("AI trích xuất, backend kiểm chứng.", ["Adapter OpenAI-compatible, JSON có schema, timeout và giới hạn retry.", "Mọi quote phải khớp nguồn; cảnh báo tổng hợp theo quy tắc minh bạch.", "Chưa cấu hình provider: không tuyên bố đã kiểm thử suy luận AI thật."]),
        ("Tiến trình + ý định thanh toán.", ["Timeline tính quy tắc độc lập trên từng tiền tố; không rò rỉ tin nhắn tương lai.", "QR giải mã cục bộ; không mở URL, không xác minh chủ tài khoản.", "Trùng dữ liệu không đồng nghĩa giao dịch an toàn. Thiếu trường giữ UNKNOWN."]),
        ("Đo lường thật. Giới hạn thật.", [metric_text, "72 hội thoại hư cấu, 18 họ mẫu tương quan; 48 development / 24 test.", "B1 live LLM và live hybrid chưa chạy. Không suy rộng độ chính xác ngoài đời."]),
        ("Quyền riêng tư là mặc định.", ["Không lưu lịch sử nội dung; React memory, consent, không raw-content logs.", "Dữ liệu đã gửi provider tuân chính sách riêng; không hứa xóa ở đó.", "Public deployment cần tài khoản và ủy quyền của chủ dự án."]),
        ("Bước tiếp: thử nghiệm có kiểm soát.", ["Kết nối provider thật, triển khai được cấp phép và smoke URL công khai.", "Đánh giá độc lập trên dữ liệu có đồng ý và kiểm thử khả dụng thực tế.", "Không gán tội, không hứa ngăn mọi lừa đảo. Liên hệ chủ dự án: CHƯA ĐIỀN."]),
    ]
    w, h = 960, 540
    c = canvas.Canvas(str(OUT / "BEFORE_Pitch_Draft.pdf"), pagesize=(w,h))
    c.setTitle("BEFORE — 10-slide pitch draft, deployment pending")
    screenshot = ROOT / "frontend/artifacts/landing-desktop.png"
    for i, (title, bullets) in enumerate(slides):
        c.setFillColor(colors.HexColor("#f8f7fa")); c.rect(0,0,w,h,fill=1,stroke=0)
        c.setFillColor(PINK); c.rect(0,h-10,w,10,fill=1,stroke=0)
        paragraph(c, "BEFORE / BẢN NHÁP", 45, h-34, w-90, 11, PINK, bold=True)
        y = paragraph(c, title, 45, h-85, w-90, 28, INK, bold=True)-30
        for bullet in bullets:
            y = paragraph(c, "• " + bullet, 45, y, w-90, 16, INK)-18
        if i == 4 and screenshot.exists():
            # Screenshot provenance: real Playwright capture; include only when supplied.
            c.drawImage(str(screenshot), 500, 20, width=400, height=230, preserveAspectRatio=True, anchor="c")
        paragraph(c, f"{i+1}/10  •  Dữ liệu minh họa hư cấu  •  Không phải dịch vụ MoMo/ngân hàng", 45, 27, w-90, 8, MUTED)
        c.showPage()
    c.save()
    assert len(PdfReader(OUT / "BEFORE_Pitch_Draft.pdf").pages) == 10


if __name__ == "__main__":
    setup(); guide(); deck()
    print("Generated one-page A4 guide and 10-slide draft pitch PDF. Public URL and live model remain pending.")
