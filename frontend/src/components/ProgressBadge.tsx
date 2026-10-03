import { useTranslation } from 'react-i18next'

import type { Progress } from '../api/types.ts'
import { Badge, type Tone } from './ui/Badge.tsx'

const TONE: Record<Progress, Tone> = {
  not_started: 'neutral',
  in_progress: 'blue',
  submitted: 'violet',
  graded: 'green',
  abandoned: 'amber',
}

export function ProgressBadge({ progress }: { progress: Progress }) {
  const { t } = useTranslation()
  return <Badge tone={TONE[progress]}>{t(`progress.${progress}`)}</Badge>
}
