'use client';
import { useEffect, useState } from 'react';
import { api, sourceLabel, type AnalyticsData } from '@/lib/api';
import { useHub } from './workspace';

export function AnalyticsPanel() {
  const hub = useHub();
  const [data, setData] = useState<AnalyticsData | null>(null);

  useEffect(() => {
    if (!hub.session) { setData(null); return; }
    let active = true;
    api<AnalyticsData>('/v1/analytics')
      .then(value => {
        if (active && value && typeof value.total_tasks === 'number') setData(value);
      })
      .catch(() => { if (active) setData(null); });
    return () => { active = false; };
  }, [hub.session?.workspace.id, hub.tasks.length, hub.proposals.length, hub.sources.length]);

  if (!data) return null;

  const maxWeek = Math.max(
    1,
    ...data.weekly_activity.map(w => Math.max(w.created, w.completed, w.updates_merged)),
  );
  const pct = (value: number) => `${Math.round(value * 100)}%`;

  return (
    <section className="analytics-panel panel" aria-label="Phân tích thực thi từ dữ liệu thật">
      <div className="section-title">
        <h2>Phân tích thực thi</h2>
        <span className="tag mint">{data.total_tasks} công việc · {data.sources_total} nguồn lưu trữ</span>
      </div>

      <div className="analytics-kpis">
        <div className="analytics-kpi">
          <span>Bản sao đã tránh được</span>
          <strong>{data.duplicates_avoided}</strong>
          <small>Lần gộp sửa hạn &amp; nguồn vào cùng ID</small>
        </div>
        <div className="analytics-kpi">
          <span>Tỉ lệ có bằng chứng</span>
          <strong>{pct(data.evidence_coverage_rate)}</strong>
          <small>{data.evidence_grounded_tasks}/{data.total_tasks} việc khớp trích dẫn</small>
        </div>
        <div className="analytics-kpi">
          <span>Tỉ lệ hoàn thành</span>
          <strong>{pct(data.completion_rate)}</strong>
          <small>{data.by_status.done || 0} đã xong · {data.drifting_tasks} đang trôi hạn</small>
        </div>
        <div className="analytics-kpi">
          <span>Tỉ lệ duyệt đề xuất</span>
          <strong>{pct(data.proposals.approval_rate)}</strong>
          <small>{data.proposals.accepted} duyệt · {data.proposals.rejected} bỏ qua</small>
        </div>
      </div>

      <div className="analytics-chart-wrap">
        <div className="analytics-chart-head">
          <strong>Nhịp 4 tuần gần nhất</strong>
          <div className="chart-legend">
            <span><i className="dot created" />Tạo mới</span>
            <span><i className="dot merged" />Gộp cập nhật</span>
            <span><i className="dot completed" />Hoàn thành</span>
          </div>
        </div>
        <div className="weekly-bars" role="img" aria-label="Biểu đồ hoạt động 4 tuần">
          {data.weekly_activity.map(week => {
            const label = week.week_start.slice(5).split('-').reverse().join('/');
            return (
              <div className="week-col" key={week.week_start}>
                <div className="week-bar-group">
                  <span
                    className="bar created"
                    style={{ height: `${Math.max(4, (week.created / maxWeek) * 56)}px` }}
                    title={`Tuần ${label}: ${week.created} tạo mới`}
                  />
                  <span
                    className="bar merged"
                    style={{ height: `${Math.max(4, (week.updates_merged / maxWeek) * 56)}px` }}
                    title={`Tuần ${label}: ${week.updates_merged} gộp cập nhật`}
                  />
                  <span
                    className="bar completed"
                    style={{ height: `${Math.max(4, (week.completed / maxWeek) * 56)}px` }}
                    title={`Tuần ${label}: ${week.completed} hoàn thành`}
                  />
                </div>
                <small>{label}</small>
              </div>
            );
          })}
        </div>
      </div>

      {Object.keys(data.sources_by_provider).length > 0 && (
        <div className="provider-breakdown">
          {Object.entries(data.sources_by_provider).map(([provider, count]) => (
            <span className="tag neutral" key={provider}>
              {sourceLabel[provider] || provider}: {count}
            </span>
          ))}
        </div>
      )}
      <p className="small-text muted">{data.notice}</p>
    </section>
  );
}
