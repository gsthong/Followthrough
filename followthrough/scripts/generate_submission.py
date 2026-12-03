"""Real local PDF drafts; no invented public URL, live integration or recording."""
from html import escape
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'submission'
FONT=Path('/usr/share/fonts/TTF')


def text(c,value,x,y,width,size=12):
    paragraph=Paragraph(escape(value).replace('\n','<br/>'),ParagraphStyle('ft',fontName='FT',fontSize=size,leading=size*1.5,textColor='#24253b'))
    _,height=paragraph.wrap(width,2000)
    paragraph.drawOn(c,x,y-height)
    return y-height


def main():
    OUT.mkdir(exist_ok=True)
    pdfmetrics.registerFont(TTFont('FT',str(FONT/'DejaVuSans.ttf')))
    c=canvas.Canvas(str(OUT/'FOLLOWTHROUGH_User_Guide_A4.pdf'),pagesize=A4)
    w,h=A4
    y=text(c,'FOLLOWTHROUGH',38,h-35,w-76,26)-10
    y=text(c,'Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.',38,y,w-76,12)-22
    sections=[('Tình trạng bản dùng thử','URL đã xác minh: https://followthrough.3-107-40-202.sslip.io . Bản cloud đang cũ hơn local; cập nhật release chờ khôi phục SSH. Model/ASR cloud phụ thuộc tunnel máy phát triển, hiện không cam kết khả dụng. Local: http://127.0.0.1:3100.'),('1. Mở không gian','Chọn dùng thử để có workspace hư cấu riêng. Hoặc nhập mã phiên workspace riêng do chủ vận hành cấp; mã được kiểm tra ở máy chủ và lưu cookie HttpOnly, không phải API key.'),('2. Ghi nhận cam kết','Vào Ghi nhận, chọn kịch bản mẫu hoặc nhập transcript. Mẫu chính xác được gắn DEMO_FIXTURE, không phải AI thật. Nội dung tùy ý cần cấu hình LLM; khi thiếu model, bạn vẫn tạo/sửa việc thủ công.'),('3. Kiểm tra và theo dõi','Mở Inbox AI, xem trích dẫn nguồn và thay đổi trước/sau rồi duyệt/từ chối. Chuỗi API docs gồm tạo, đổi hạn, nhắc lại, bị chặn và hoàn thành giữ cùng task ID. Xem lịch sử và hoàn tác khi cần.'),('Quyền riêng tư và giới hạn','FOLLOWTHROUGH lưu nội dung bạn đồng ý gửi, bằng chứng và lịch sử trong PostgreSQL của workspace. Không nhập dữ liệu không cần thiết. Demo không được gắn tài khoản Slack/Trello của chủ vận hành. Chính sách nhà cung cấp AI riêng; xóa tại app không bảo đảm xóa vendor.'),('Tích hợp và liên hệ','Slack/Trello cần app, credentials, phạm vi được phép và kiểm thử sandbox. ASR CPU đã kiểm tra thật với mẫu tiếng Anh; xem trạng thái trước khi upload. Chưa có benchmark tiếng Việt hoặc diarization. Không liên kết chính thức với MoMo. Liên hệ chủ dự án: CHƯA ĐIỀN. Đây là hướng dẫn nháp, chưa đủ bộ nộp cuối.')]
    for heading,body in sections:
        y=text(c,heading,38,y,w-76,12)-4
        y=text(c,body,38,y,w-76,9)-16
    c.showPage();c.save()
    slides=[
      ('FOLLOWTHROUGH','Từ hội thoại đến thực thi.\nMột cam kết, một định danh, nhiều nguồn.\nBẢN NHÁP — HTTPS cloud đã kiểm tra; cập nhật release chờ SSH. Live AI local đã xác minh.'),
      ('Khoảng trống thực thi','Công việc được nói trong họp, đổi trong chat, hoàn thành ở công cụ khác.\nKhông chỉ tạo thêm task: phải duy trì đúng cam kết và lịch sử.'),
      ('Hai bề mặt, một nguồn sự thật','Web Hub độc lập và Slack adapter cùng dùng canonical database, engine, job queue và outbox.\nKhông dùng Trello card ID làm định danh chính.'),
      ('Commitment Lifecycle Intelligence','CREATE / PATCH / LINK / BLOCK / COMPLETE / CLARIFY / NO_OP.\nMột ID qua nhiều sự kiện; câu hỏi/đề xuất chưa chốt không tự thành cam kết.'),
      ('Sản phẩm chạy thật cục bộ','Hub tiếng Việt, task board, Inbox AI, evidence/history, review/undo.\nẢnh dưới là ứng dụng thật với dữ liệu hư cấu, không phải Figma.'),
      ('Pipeline có trạng thái','Nguồn có consent → durable job → trích xuất có schema → kiểm chứng nguồn/tenant/version → canonical mutation → outbox.\nWorker tách web, Postgres lưu bền.'),
      ('Tích hợp minh bạch','Slack HMAC, shortcut, commands, bridge dùng chung engine. Trello stable marker, mapping, crash recovery và pull Done có quy tắc.\nĐã test offline; chưa cài/gọi sandbox thật khi thiếu credentials.'),
      ('Kiểm chứng, không phóng đại','144 backend tests (4 PostgreSQL thật), 65 connector tests, 44 browser pass / 2 live skip trên Docker.\n7/7 bước fixture khớp, 7/7 có nguồn — KHÔNG phải độ chính xác AI. B0/B1/B2 và benchmark 120–200 ca chưa chạy.'),
      ('Con người giữ quyền quyết định','Tenant isolation, HttpOnly session, operator resource grant, version conflict, manual locks, review và undo.\nNguồn bị xóa không tiếp tục cấp quyền sửa task. Unknown remote write cần reconciliation.'),
      ('Bước chốt trước nộp','Cấu hình LLM thật, Slack/Trello sandbox được phép; kiểm thử live end-to-end.\nHTTPS: followthrough.3-107-40-202.sslip.io . Bản mới cần triển khai lại; provider cloud không độc lập máy local. Video thật ≤3 phút.\nKhông tự nhận hoàn tất P0 khi các gate ngoài còn mở.')]
    c=canvas.Canvas(str(OUT/'FOLLOWTHROUGH_Pitch_Draft.pdf'),pagesize=(960,540))
    screenshot=OUT/'FOLLOWTHROUGH_Hub_Actual.png'
    for i,(heading,body) in enumerate(slides):
        c.setFillColorRGB(.97,.97,1);c.rect(0,0,960,540,fill=1,stroke=0)
        c.setFillColorRGB(.39,.32,.87);c.rect(0,530,960,10,fill=1,stroke=0)
        text(c,heading,40,490,880,27)
        text(c,body,40,410,880,17)
        if i==4 and screenshot.exists():c.drawImage(str(screenshot),260,30,width=650,height=270,preserveAspectRatio=True)
        text(c,f'{i+1}/10 • Bản nháp • Dữ liệu hư cấu • Không có tuyên bố tích hợp MoMo',40,24,880,8)
        c.showPage()
    c.save()
    assert len(PdfReader(OUT/'FOLLOWTHROUGH_User_Guide_A4.pdf').pages)==1
    assert len(PdfReader(OUT/'FOLLOWTHROUGH_Pitch_Draft.pdf').pages)==10
    print('Generated updated A4 guide and10-slide draft PDFs with verified URL, current tests and live integration caveats.')


if __name__=='__main__':main()
