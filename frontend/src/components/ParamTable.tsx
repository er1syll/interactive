import { useTranslation } from 'react-i18next'

import { paramSpecs, type ParamSpec, type TwinOut } from '../api/types.ts'
import { formatNumber } from '../lib/format.ts'
import { Badge } from './ui/Badge.tsx'

/** Value with its unit in the user's language, e.g. "1,1 м", "10°", "9,81 м/с² (Земля)". */
export function useParamFormatter() {
  const { t, i18n } = useTranslation()
  return (spec: ParamSpec | undefined, value: number): string => {
    const number = formatNumber(value, i18n.language)
    const unit = spec?.unit ? t(`units.${spec.unit}`, { defaultValue: spec.unit }) : ''
    const withUnit = unit === '°' ? `${number}°` : unit ? `${number} ${unit}` : number
    const index = spec?.enum?.findIndex((option) => Math.abs(option - value) < 1e-9) ?? -1
    const label = index >= 0 ? spec?.['x-enum-labels']?.[index] : undefined
    return label ? `${withUnit} (${t(`enumLabels.${label}`, { defaultValue: label })})` : withUnit
  }
}

export function ParamTable({
  twin,
  params,
  locked = [],
}: {
  twin: TwinOut
  params: Record<string, number>
  locked?: string[]
}) {
  const { t } = useTranslation()
  const format = useParamFormatter()
  const specs = paramSpecs(twin)
  const live = new Set((twin.param_schema['x-live'] as string[] | undefined) ?? [])

  return (
    <dl className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
      {Object.entries(params).map(([name, value]) => (
        <div key={name} className="flex items-center justify-between gap-4 py-2">
          <dt className="text-slate-600 dark:text-slate-400">
            {t(`twins.${twin.key}.params.${name}`, { defaultValue: specs[name]?.title ?? name })}
          </dt>
          <dd className="flex items-center gap-2 font-medium tabular-nums">
            {format(specs[name], value)}
            {locked.includes(name) && <Badge>{t('params.locked')}</Badge>}
            {live.has(name) && !locked.includes(name) && <Badge tone="blue">{t('params.live')}</Badge>}
          </dd>
        </div>
      ))}
    </dl>
  )
}
