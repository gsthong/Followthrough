// DỮ LIỆU MẪU — fictional team, tasks and activity for the HR dashboard before real
// Slack / Discord / Trello tokens are connected. Not real people, not live data.
import type { HrActivity, HrActivityKind, HrChannel, HrDataset, HrPerson, HrSource, HrStatus, HrTask } from './types';

const people: HrPerson[] = [
  { id: 'p-an', name: 'Nguyễn An', role: 'Kỹ sư backend' },
  { id: 'p-bao', name: 'Trần Bảo', role: 'Trưởng nhóm' },
  { id: 'p-chi', name: 'Lê Chi', role: 'Thiết kế sản phẩm' },
  { id: 'p-dung', name: 'Phạm Dũng', role: 'Kỹ sư di động' },
  { id: 'p-ha', name: 'Võ Hà', role: 'Kiểm thử' },
  { id: 'p-linh', name: 'Đặng Linh', role: 'Vận hành' },
];

type Seed = [id: string, title: string, owner: string | null, status: HrStatus, waiting: boolean, due: string | null, project: string];
const seeds: Seed[] = [
  ['t-api-doc', 'Hoàn thiện tài liệu API thanh toán', 'p-an', 'done', false, '2026-11-29', 'Cổng thanh toán'],
  ['t-vietqr', 'Vá lỗi chậm đối soát VietQR ca tối', 'p-an', 'doing', true, '2026-12-02', 'Cổng thanh toán'],
  ['t-report-query', 'Tối ưu truy vấn báo cáo doanh thu', 'p-an', 'todo', false, '2026-12-08', 'Cổng thanh toán'],
  ['t-confirm-ui', 'Thiết kế màn hình xác nhận chuyển tiền', 'p-chi', 'done', false, '2026-11-24', 'Ứng dụng ví'],
  ['t-refund-flow', 'Thiết kế luồng hoàn tiền', 'p-chi', 'doing', false, '2026-12-03', 'Ứng dụng ví'],
  ['t-survey', 'Khảo sát người dùng về hoàn tiền', 'p-chi', 'cancelled', false, null, 'Ứng dụng ví'],
  ['t-history-ios', 'Màn hình lịch sử giao dịch (iOS)', 'p-dung', 'doing', false, '2026-12-04', 'Ứng dụng ví'],
  ['t-crash', 'Sửa lỗi ứng dụng thoát khi mở thông báo (Android)', 'p-dung', 'done', false, '2026-11-21', 'Ứng dụng ví'],
  ['t-push', 'Tích hợp thông báo đẩy', 'p-dung', 'todo', false, '2026-12-10', 'Ứng dụng ví'],
  ['t-test-plan', 'Kịch bản kiểm thử ví phiên bản 2', 'p-ha', 'doing', false, '2026-12-01', 'Ứng dụng ví'],
  ['t-regression', 'Kiểm thử hồi quy bản 2.3', 'p-ha', 'todo', false, '2026-12-05', 'Ứng dụng ví'],
  ['t-slides', 'Chuẩn bị slide báo cáo tháng 11', 'p-bao', 'todo', false, '2026-12-02', 'Vận hành nhóm'],
  ['t-onboarding', 'Viết hướng dẫn cho thành viên mới', null, 'todo', false, null, 'Vận hành nhóm'],
  ['t-access', 'Rà soát quyền truy cập hệ thống', 'p-linh', 'done', false, '2026-11-26', 'Vận hành nhóm'],
  ['t-oncall', 'Cập nhật quy trình trực sự cố', 'p-linh', 'doing', false, '2026-12-03', 'Vận hành nhóm'],
];

type Act = [day: number, time: string, person: string | null, task: string, kind: HrActivityKind, summary: string, channel: HrChannel];
const acts: Act[] = [
  [17, '09:10', 'p-bao', 't-api-doc', 'created', 'Giao việc “Hoàn thiện tài liệu API thanh toán” cho An trong cuộc họp đầu tuần', 'meeting'],
  [17, '09:12', 'p-an', 't-api-doc', 'started', 'Nhận việc tài liệu API thanh toán, hạn 28/11', 'meeting'],
  [17, '10:30', 'p-bao', 't-crash', 'created', 'Tạo việc sửa lỗi ứng dụng thoát khi mở thông báo', 'trello'],
  [17, '14:05', 'p-dung', 't-crash', 'started', 'Bắt đầu xử lý lỗi ứng dụng thoát trên Android', 'slack'],
  [18, '08:45', 'p-bao', 't-confirm-ui', 'created', 'Giao Chi thiết kế màn hình xác nhận chuyển tiền', 'slack'],
  [18, '09:20', 'p-chi', 't-confirm-ui', 'started', 'Bắt đầu phác thảo màn hình xác nhận chuyển tiền', 'discord'],
  [18, '16:40', 'p-linh', 't-access', 'created', 'Mở việc rà soát quyền truy cập hệ thống theo yêu cầu quý', 'hub'],
  [19, '11:00', 'p-ha', 't-test-plan', 'created', 'Nhận viết kịch bản kiểm thử ví phiên bản 2', 'meeting'],
  [19, '15:25', 'p-chi', 't-survey', 'created', 'Đề xuất khảo sát người dùng về hoàn tiền', 'discord'],
  [20, '10:10', 'p-dung', 't-history-ios', 'created', 'Nhận làm màn hình lịch sử giao dịch trên iOS', 'trello'],
  [20, '17:30', 'p-an', 't-api-doc', 'evidence', 'Gửi bản nháp đầu tài liệu API để nhóm góp ý', 'slack'],
  [21, '09:50', 'p-dung', 't-crash', 'completed', 'Hoàn thành sửa lỗi ứng dụng thoát khi mở thông báo', 'trello'],
  [21, '13:15', 'p-linh', 't-access', 'started', 'Bắt đầu rà soát danh sách tài khoản có quyền quản trị', 'hub'],
  [22, '10:40', 'p-bao', 't-vietqr', 'created', 'Giao An vá lỗi chậm đối soát VietQR ca tối', 'meeting'],
  [22, '10:42', 'p-an', 't-vietqr', 'started', 'Nhận việc vá lỗi đối soát VietQR, hạn 28/11', 'meeting'],
  [24, '11:20', 'p-chi', 't-confirm-ui', 'completed', 'Bàn giao thiết kế màn hình xác nhận chuyển tiền', 'discord'],
  [24, '15:00', 'p-bao', 't-refund-flow', 'created', 'Giao Chi thiết kế luồng hoàn tiền', 'slack'],
  [24, '16:10', 'p-bao', 't-survey', 'cancelled', 'Hủy khảo sát hoàn tiền vì đã có dữ liệu từ đợt trước', 'discord'],
  [25, '09:00', 'p-ha', 't-test-plan', 'started', 'Bắt đầu viết kịch bản kiểm thử, ưu tiên luồng chuyển tiền', 'hub'],
  [25, '14:30', 'p-chi', 't-refund-flow', 'started', 'Bắt đầu thiết kế luồng hoàn tiền', 'discord'],
  [26, '10:05', 'p-linh', 't-access', 'completed', 'Hoàn thành rà soát quyền truy cập, đã thu hồi 4 tài khoản thừa', 'hub'],
  [26, '16:20', 'p-dung', 't-history-ios', 'started', 'Bắt đầu làm màn hình lịch sử giao dịch', 'slack'],
  [27, '09:30', 'p-bao', 't-api-doc', 'due_changed', 'Dời hạn tài liệu API thanh toán từ 28/11 sang 29/11', 'slack'],
  [27, '11:45', 'p-an', 't-vietqr', 'due_changed', 'Dời hạn vá lỗi VietQR từ 28/11 sang 02/12 để đối chiếu thêm biên nhận', 'slack'],
  [27, '15:10', 'p-linh', 't-oncall', 'created', 'Nhận cập nhật quy trình trực sự cố', 'meeting'],
  [28, '08:55', 'p-an', 't-vietqr', 'waiting', 'Đang chờ mẫu log webhook từ cổng ngân hàng để tiếp tục', 'slack'],
  [28, '10:00', 'p-bao', 't-slides', 'created', 'Nhận chuẩn bị slide báo cáo tháng 11', 'meeting'],
  [28, '10:05', 'p-bao', 't-onboarding', 'created', 'Nêu việc viết hướng dẫn cho thành viên mới, chưa chốt ai làm', 'meeting'],
  [28, '14:40', 'p-ha', 't-regression', 'created', 'Nhận kiểm thử hồi quy bản 2.3', 'trello'],
  [28, '16:00', 'p-linh', 't-oncall', 'started', 'Bắt đầu viết lại quy trình trực sự cố', 'hub'],
  [29, '09:15', 'p-an', 't-api-doc', 'completed', 'Hoàn thành tài liệu API thanh toán, Bảo đã xác nhận bản cuối', 'slack'],
  [29, '10:30', 'p-an', 't-report-query', 'created', 'Nhận tối ưu truy vấn báo cáo doanh thu', 'trello'],
  [29, '13:50', 'p-chi', 't-refund-flow', 'edited', 'Bổ sung bước xác nhận lý do hoàn tiền vào thiết kế', 'discord'],
  [29, '15:20', 'p-dung', 't-push', 'created', 'Nhận tích hợp thông báo đẩy', 'trello'],
  [30, '09:05', 'p-ha', 't-test-plan', 'evidence', 'Chia sẻ 32 ca kiểm thử đầu tiên cho nhóm xem', 'slack'],
  [30, '10:20', 'p-dung', 't-history-ios', 'edited', 'Thêm bộ lọc theo tháng cho màn hình lịch sử giao dịch', 'discord'],
  [30, '11:40', 'p-bao', 't-regression', 'dependency', 'Ghi chú: kiểm thử hồi quy chờ xong kịch bản kiểm thử ví', 'hub'],
  [30, '14:15', 'p-linh', 't-oncall', 'edited', 'Gửi bản nháp quy trình trực sự cố để góp ý', 'slack'],
];

const pad = (n: number) => String(n).padStart(2, '0');
const at = (day: number, time: string) => `2026-11-${pad(day)}T${time}:00+07:00`;

function build(): HrDataset {
  const activities: HrActivity[] = acts.map(([day, time, personId, taskId, kind, summary, channel], index) => ({ id: `a-${index}`, at: at(day, time), personId, taskId, kind, summary, channel }));
  const lastTouched = new Map<string, string>();
  for (const item of activities) if ((lastTouched.get(item.taskId) || '') < item.at) lastTouched.set(item.taskId, item.at);
  const tasks: HrTask[] = seeds.map(([id, title, ownerId, status, waiting, dueDate, project]) => ({ id, title, ownerId, status, waiting, dueDate, project, updatedAt: lastTouched.get(id) || at(17, '09:00') }));
  return { label: 'Dữ liệu mẫu', isSample: true, people, tasks, activities, note: 'DỮ LIỆU MẪU: nhóm, công việc và hoạt động đều hư cấu, dùng để xem trước bảng theo dõi khi chưa kết nối Slack, Discord, Trello bằng token thật.' };
}

export const sampleSource: HrSource = {
  id: 'sample',
  label: 'Dữ liệu mẫu',
  description: 'Nhóm hư cấu 6 người, hoạt động từ Slack, Discord, Trello và cuộc họp',
  isSample: true,
  load: async () => build(),
};
