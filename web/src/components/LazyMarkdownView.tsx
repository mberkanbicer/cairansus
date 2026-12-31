import { lazy, Suspense } from 'react'

const InnerMarkdownView = lazy(() =>
  import('./MarkdownView').then((mod) => ({ default: mod.MarkdownView }))
)

export function MarkdownView({
  content,
  className,
}: {
  content: string
  className?: string
}) {
  return (
    <Suspense
      fallback={
        <div className={`whitespace-pre-wrap text-xs text-[#6c6a64] ${className ?? ''}`}>
          {content}
        </div>
      }
    >
      <InnerMarkdownView content={content} className={className} />
    </Suspense>
  )
}
