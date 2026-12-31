import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'

interface MarkdownViewProps {
  content: string
  className?: string
}

export function MarkdownView({ content, className = '' }: MarkdownViewProps) {
  return (
    <div className={`markdown-body space-y-2.5 leading-[1.6] text-[#3d3d3a] ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h1: ({ children }) => (
            <h1 className="border-b border-[#e6dfd8] pb-1.5 font-serif text-xl font-normal tracking-tight text-[#141413]">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="mt-4 font-serif text-base font-normal tracking-tight text-[#141413]">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="mt-2.5 font-sans text-xs font-semibold text-[#252523]">
              {children}
            </h3>
          ),
          p: ({ children }) => <p className="text-[#3d3d3a]">{children}</p>,
          strong: ({ children }) => (
            <strong className="font-semibold text-[#141413]">{children}</strong>
          ),
          ul: ({ children }) => (
            <ul className="list-disc space-y-1 pl-4 text-[#3d3d3a] marker:text-[#cc785c]">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal space-y-1 pl-4 text-[#3d3d3a] marker:text-[#cc785c]">
              {children}
            </ol>
          ),
          blockquote: ({ children }) => (
            <blockquote className="rounded-r-lg border-l-2 border-[#cc785c] bg-[#f5f0e8] px-3 py-1.5 italic text-[#524f49]">
              {children}
            </blockquote>
          ),
          code: ({ className: codeClass, children }) => {
            const isBlock = Boolean(codeClass && codeClass.includes('language-'))
            if (isBlock) {
              return (
                <code className="dark-scroll block overflow-x-auto rounded-lg border border-[#252320] bg-[#181715] p-3 font-mono text-[11px] leading-relaxed text-[#faf9f5]">
                  {children}
                </code>
              )
            }
            return (
              <code className="rounded border border-[#e6dfd8] bg-[#efe9de] px-1.5 py-0.5 font-mono text-[11px] text-[#252523]">
                {children}
              </code>
            )
          },
          pre: ({ children }) => <pre className="my-2 overflow-x-auto">{children}</pre>,
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto rounded-lg border border-[#e6dfd8] bg-[#fcfbf8]">
              <table className="w-full border-collapse text-left text-[11px]">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-[#efe9de] text-[#141413]">{children}</thead>
          ),
          th: ({ children }) => (
            <th className="border-b border-[#e6dfd8] px-2.5 py-1.5 font-semibold">{children}</th>
          ),
          td: ({ children }) => (
            <td className="border-b border-[#ebe6df] px-2.5 py-1.5 text-[#3d3d3a]">
              {children}
            </td>
          ),
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="text-[#a9583e] underline decoration-[#cc785c]/40 hover:text-[#141413]"
            >
              {children}
            </a>
          ),
          hr: () => <hr className="border-[#e6dfd8]" />,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
