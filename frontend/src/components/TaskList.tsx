import { useTranslation } from 'react-i18next'

import type { TaskPublic } from '../api/types.ts'
import { Markdown } from './Markdown.tsx'
import { Badge } from './ui/Badge.tsx'

export function TaskList({ tasks }: { tasks: TaskPublic[] }) {
  const { t } = useTranslation()
  return (
    <ol className="space-y-3">
      {tasks.map((task) => (
        <li
          key={task.id}
          className="flex gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800"
        >
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold dark:bg-slate-800">
            {task.order_index}
          </span>
          <div className="min-w-0 flex-1">
            <Markdown className="text-sm">{task.prompt_md}</Markdown>
            {task.choices && (
              <ul className="mt-2 flex flex-wrap gap-2">
                {task.choices.map((choice) => (
                  <li key={choice} className="rounded-md bg-slate-50 px-2 py-0.5 text-xs dark:bg-slate-800">
                    {choice}
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-2 flex gap-2">
              <Badge>{t(`taskType.${task.type}`)}</Badge>
              <Badge tone="blue">{t('lab.points', { count: task.points })}</Badge>
            </div>
          </div>
        </li>
      ))}
    </ol>
  )
}
