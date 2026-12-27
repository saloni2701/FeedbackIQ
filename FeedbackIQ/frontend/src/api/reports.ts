import { http } from './client';
import { mockFeedback } from '../data/mock';

export interface Share {
  count: number;
  percent: number;
}
export interface AreaScore {
  aspect: string;
  mentions: number;
  positive: number;
  neutral: number;
  negative: number;
  /** (positive - negative) / mentions, from -1 to +1 */
  net: number;
}
export interface Example {
  text: string;
  score: number;
  source: string;
}
export interface SentimentReport {
  total: number;
  positive: Share;
  neutral: Share;
  negative: Share;
  /** average sentiment score, from -1 to +1 */
  netScore: number;
  bestAreas: AreaScore[];
  worstAreas: AreaScore[];
  examples: { positive: Example[]; neutral: Example[]; negative: Example[] };
}

const useMock = import.meta.env.VITE_USE_MOCK !== 'false';
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

const mockReport: SentimentReport = {
  total: 12480,
  positive: { count: 7613, percent: 61 },
  neutral: { count: 1498, percent: 12 },
  negative: { count: 3369, percent: 27 },
  netScore: 0.34,
  bestAreas: [
    { aspect: 'Ease of use', mentions: 1610, positive: 68, neutral: 18, negative: 14, net: 0.54 },
    { aspect: 'Customer support', mentions: 980, positive: 55, neutral: 15, negative: 30, net: 0.25 },
  ],
  worstAreas: [
    { aspect: 'Speed and performance', mentions: 1920, positive: 44, neutral: 16, negative: 40, net: 0.04 },
    { aspect: 'Price and value', mentions: 1205, positive: 36, neutral: 24, negative: 40, net: -0.04 },
  ],
  examples: {
    positive: [
      { text: 'Loved the new layout, much easier to find things.', score: 0.86, source: 'Review' },
      { text: 'Support was helpful and answered within the hour.', score: 0.8, source: 'Review' },
    ],
    neutral: [
      { text: 'Just started using it, still exploring.', score: 0.0, source: 'Survey' },
      { text: 'I use it a few times a week.', score: 0.0, source: 'Survey' },
    ],
    negative: [
      { text: 'Everything has become very slow since the last update.', score: -0.72, source: 'Support ticket' },
      { text: 'My card was charged twice and retrying the payment failed.', score: -0.7, source: 'Survey' },
    ],
  },
};

export async function getSentimentReport(): Promise<SentimentReport> {
  if (useMock) {
    await wait(250);
    return mockReport;
  }
  return (await http.get<SentimentReport>('/api/sentiment-report')).data;
}

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

/** Downloads every comment with its sentiment, score and area as a CSV file. */
export async function downloadFeedbackCsv(): Promise<void> {
  if (useMock) {
    const q = (v: string) => `"${v.replace(/"/g, '""')}"`;
    const lines = ['date,source,text,sentiment,area', ...mockFeedback.map((f) => [f.date, q(f.source), q(f.text), f.sentiment, q(f.aspect)].join(','))];
    saveBlob(new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' }), 'feedbackiq-sentiment.csv');
    return;
  }
  // The token is sent by the shared API client, which a plain download link could not do.
  const res = await http.get<Blob>('/api/export/feedback.csv', { responseType: 'blob', timeout: 120000 });
  saveBlob(res.data, 'feedbackiq-sentiment.csv');
}
