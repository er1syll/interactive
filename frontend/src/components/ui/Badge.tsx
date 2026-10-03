import type { ReactNode } from 'react'

export type Tone = 'neutral' | 'blue' | 'green' | 'amber' | 'red' | 'violet'

const TONES: Record<Tone, string> = {
  neutral: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  blue: 'bg-blue-50 text-blue-800 dark:bg-blue-950 dark:text-blue-200',
  green: 'bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200',
  amber: 'bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-200',
  red: 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200',
  violet: 'bg-violet-50 text-violet-800 dark:bg-violet-950 dark:text-violet-200',
}

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}
    >
      {children}
    </span>
  )
}
