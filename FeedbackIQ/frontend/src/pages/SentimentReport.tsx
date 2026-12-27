import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { authErrorMessage } from '../api/auth';
import { getTrends } from '../api/feedback';
import { downloadFeedbackCsv, getSentimentReport, type AreaScore, type Example } from '../api/reports';
import { Card, PageHeader, SentimentBar, StatCard, Status } from '../components/ui';
import { chartColors, useTheme } from '../context/ThemeContext';
import { useAsync } from '../hooks/useAsync';

const signed = (n: number) => `${n > 0 ? '+' : ''}${n.toFixed(2)}`;

function AreaList({ areas }: { areas: AreaScore[] }) {
  if (areas.length === 0) return <p className="m-0 text-mut">Not enough comments yet. Each area needs at least 3.</p>;
  return (
    <ul className="m-0 flex list-none flex-col gap-5 p-0">
      {areas.map((a) => (
        <li key={a.aspect}>
          <div className="mb-1.5 flex flex-wrap justify-between gap-x-3 text-[15px]">
            <span className="font-medium">{a.aspect}</span>
            <span className="text-mut">Net {signed(a.net)} · {a.mentions.toLocaleString()} comments</span>
          </div>
          <SentimentBar label={a.aspect} positive={a.positive} neutral={a.neutral} negative={a.negative} />
          <div className="mt-1 text-sm text-mut">{a.positive}% positive / {a.neutral}% neutral / {a.negative}% negative</div>
        </li>
      ))}
    </ul>
  );
}

function Quotes({ title, tone, items }: { title: string; tone: string; items: Example[] }) {
  return (
    <div>
      <h3 className={`mb-3 mt-0 text-base font-semibold ${tone}`}>{title}</h3>
      {items.length === 0 ? (
        <p className="m-0 text-sm text-mut">No comments in this group.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {items.map((e) => (
            <li key={e.text} className="rounded-lg bg-soft p-3 text-[15px]">
              “{e.text}”
              <div className="mt-1 text-[13px] text-mut">{e.source} · score {signed(e.score)}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function SentimentReport() {
  const { theme } = useTheme();
  const c = chartColors[theme];
  const state = useAsync(() => Promise.all([getSentimentReport(), getTrends()]));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function download() {
    setBusy(true);
    setError(null);
    try {
      await downloadFeedbackCsv();
    } catch (err) {
      setError(authErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Sentiment report" subtitle="How customers feel overall, which areas they like or dislike, and what they actually wrote.">
        <button
          type="button"
          onClick={download}
          disabled={busy}
          className="min-h-[46px] rounded-lg border border-acc px-5 text-[15px] font-medium text-acc hover:bg-soft disabled:opacity-60"
        >
          {busy ? 'Preparing…' : 'Download all comments (CSV)'}
        </button>
      </PageHeader>
      {error && <p role="alert" className="rounded-lg border border-neg p-3 text-sm text-neg">{error}</p>}

      <Status state={state}>
        {([report, trends]) =>
          report.total === 0 ? (
            <section className="rounded-xl border border-line bg-card p-8">
              <h2 className="m-0 text-[19px] font-semibold">No comments yet</h2>
              <p className="mb-5 mt-1.5 text-[17px]">Add some feedback and the sentiment report will appear here.</p>
              <Link to="/upload" className="inline-flex min-h-[46px] items-center rounded-lg bg-acc px-6 text-[15px] font-medium text-page">
                Add feedback
              </Link>
            </section>
          ) : (
            <>
              <section aria-label="Overall sentiment" className="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-5">
                <StatCard label="Positive" value={`${report.positive.percent}%`} note={`${report.positive.count.toLocaleString()} comments`} noteClass="text-pos" />
                <StatCard label="Neutral" value={`${report.neutral.percent}%`} note={`${report.neutral.count.toLocaleString()} comments`} />
                <StatCard label="Negative" value={`${report.negative.percent}%`} note={`${report.negative.count.toLocaleString()} comments`} noteClass="text-neg" />
                <StatCard label="Average mood score" value={signed(report.netScore)} note="Scale −1 to +1" />
              </section>

              <Card title="Overall split" subtitle={`All ${report.total.toLocaleString()} comments in this period. Green is positive, gray is neutral, red is negative.`}>
                <SentimentBar label="All comments" positive={report.positive.percent} neutral={report.neutral.percent} negative={report.negative.percent} />
              </Card>

              <Card title="Mood by week" subtitle="Share of comments in each group, per week">
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                      <CartesianGrid stroke={c.grid} vertical={false} />
                      <XAxis dataKey="week" stroke={c.text} tick={{ fontSize: 13, fill: c.text }} />
                      <YAxis stroke={c.text} tick={{ fontSize: 13, fill: c.text }} unit="%" domain={[0, 100]} />
                      <Tooltip contentStyle={{ background: c.tip, border: `1px solid ${c.grid}`, borderRadius: 8 }} />
                      <Legend />
                      <Bar dataKey="positive" name="Positive" stackId="mood" fill={c.pos} />
                      <Bar dataKey="neutral" name="Neutral" stackId="mood" fill={c.neu} />
                      <Bar dataKey="negative" name="Negative" stackId="mood" fill={c.neg} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <div className="grid grid-cols-[repeat(auto-fit,minmax(380px,1fr))] gap-5">
                <Card title="Areas customers like most" subtitle="Highest net score (positive minus negative)">
                  <AreaList areas={report.bestAreas} />
                </Card>
                <Card title="Areas that need attention" subtitle="Lowest net score">
                  <AreaList areas={report.worstAreas} />
                </Card>
              </div>

              <Card title="What customers actually wrote" subtitle="The clearest examples from each group">
                <div className="grid grid-cols-[repeat(auto-fit,minmax(280px,1fr))] gap-6">
                  <Quotes title="Positive" tone="text-pos" items={report.examples.positive} />
                  <Quotes title="Neutral" tone="text-mut" items={report.examples.neutral} />
                  <Quotes title="Negative" tone="text-neg" items={report.examples.negative} />
                </div>
              </Card>

              <p className="m-0 text-sm text-mut">
                Sentiment is detected automatically and can misread sarcasm or unusual wording. Treat it as a guide and review important comments yourself.
              </p>
            </>
          )
        }
      </Status>
    </>
  );
}
