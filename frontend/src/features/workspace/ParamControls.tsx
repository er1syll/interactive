import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { paramSpecs, type ParamSpec, type TwinOut } from '../../api/types.ts'
import { useParamFormatter } from '../../components/ParamTable.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import type { Params } from '../../realtime/protocol.ts'

function decimals(step: number): number {
  const text = String(step)
  return text.includes('.') ? text.split('.')[1]!.length : 0
}

function snap(value: number, spec: ParamSpec): number {
  const min = spec.minimum ?? -Infinity
  const max = spec.maximum ?? Infinity
  const clamped = Math.min(max, Math.max(min, value))
  if (!spec.step) return clamped
  const base = Number.isFinite(min) ? min : 0
  const snapped = base + Math.round((clamped - base) / spec.step) * spec.step
  return Number(snapped.toFixed(decimals(spec.step)))
}

/** Order parameters by the schema's ``x-group`` sections; the rest go last. */
function groups(twin: TwinOut): [string | null, string[]][] {
  const names = Object.keys(paramSpecs(twin))
  const declared = (twin.param_schema['x-group'] as Record<string, string[]> | undefined) ?? {}
  const seen = new Set<string>()
  const out: [string | null, string[]][] = []
  for (const [group, members] of Object.entries(declared)) {
    const present = members.filter((n) => names.includes(n))
    present.forEach((n) => seen.add(n))
    if (present.length) out.push([group, present])
  }
  const rest = names.filter((n) => !seen.has(n))
  if (rest.length) out.push([null, rest])
  return out
}

export interface ParamControlsProps {
  twin: TwinOut
  values: Params
  runParams: Params | null
  locked: string[]
  live: string[]
  runActive: boolean
  canControl: boolean
  onChange: (name: string, value: number) => void
}

export function ParamControls(props: ParamControlsProps) {
  const { t } = useTranslation()
  const { twin } = props
  return (
    <div className="space-y-5">
      {groups(twin).map(([group, names]) => (
        <fieldset key={group ?? '_'}>
          {group && (
            <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {t(`twins.${twin.key}.groups.${group}`, { defaultValue: group })}
            </legend>
          )}
          <div className="space-y-3">
            {names.map((name) => (
              <ParamRow key={name} name={name} {...props} />
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  )
}

function ParamRow({
  name,
  twin,
  values,
  runParams,
  locked,
  live,
  runActive,
  canControl,
  onChange,
}: ParamControlsProps & { name: string }) {
  const { t, i18n } = useTranslation()
  const format = useParamFormatter()
  const spec = paramSpecs(twin)[name]!
  const value = values[name] ?? spec.default
  const isLocked = locked.includes(name)
  const isLive = live.includes(name)
  const pending = runActive && !isLive && !isLocked && runParams !== null && runParams[name] !== value
  const disabled = !canControl || isLocked
  const id = `param-${name}`
  const label = t(`twins.${twin.key}.params.${name}`, { defaultValue: spec.title ?? name })

  const shown = new Intl.NumberFormat(i18n.language, {
    useGrouping: false,
    maximumFractionDigits: 6,
  }).format(value)
  const [text, setText] = useState(shown)
  useEffect(() => setText(shown), [shown])

  function commitText() {
    const parsed = Number(text.replace(',', '.').trim())
    if (text.trim() === '' || !Number.isFinite(parsed)) {
      setText(shown)
      return
    }
    const next = snap(parsed, spec)
    if (next !== value) onChange(name, next)
    else setText(shown)
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2 text-sm">
        <label htmlFor={id} className="text-slate-700 dark:text-slate-300">
          {label}
        </label>
        <span className="flex items-center gap-1.5">
          {isLocked && <Badge>{t('params.locked')}</Badge>}
          {isLive && !isLocked && runActive && <Badge tone="blue">{t('workspace.appliesNow')}</Badge>}
          {pending && <Badge tone="amber">{t('workspace.afterReset')}</Badge>}
        </span>
      </div>
      {spec.enum ? (
        <select
          id={id}
          className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm disabled:opacity-60 dark:border-slate-700 dark:bg-slate-950"
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(name, Number(e.target.value))}
        >
          {spec.enum.map((option) => (
            <option key={option} value={option}>
              {format(spec, option)}
            </option>
          ))}
        </select>
      ) : (
        <div className="mt-1 flex items-center gap-2">
          <input
            id={id}
            type="range"
            className="w-full accent-blue-700 disabled:opacity-50 dark:accent-blue-400"
            min={spec.minimum}
            max={spec.maximum}
            step={spec.step ?? 'any'}
            value={value}
            disabled={disabled}
            onChange={(e) => onChange(name, snap(Number(e.target.value), spec))}
          />
          <input
            aria-label={label}
            className="w-20 rounded-md border border-slate-300 bg-white px-2 py-1 text-right text-sm tabular-nums disabled:opacity-60 dark:border-slate-700 dark:bg-slate-950"
            inputMode="decimal"
            value={text}
            disabled={disabled}
            onChange={(e) => setText(e.target.value)}
            onBlur={commitText}
            onKeyDown={(e) => e.key === 'Enter' && commitText()}
          />
          <span className="w-10 text-xs text-slate-500 dark:text-slate-400">
            {spec.unit ? t(`units.${spec.unit}`, { defaultValue: spec.unit }) : ''}
          </span>
        </div>
      )}
    </div>
  )
}
