import type { ReactNode } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

const heading = ({ children }: { children?: ReactNode }) => (
  <h3 className="mt-5 font-display text-base font-semibold text-ink">{children}</h3>
)

const components: Components = {
  h1: heading,
  h2: heading,
  h3: heading,
  h4: heading,
  p: ({ children }) => <p>{children}</p>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  ul: ({ children }) => <ul className="list-disc space-y-1.5 pl-5 marker:text-accent-ink">{children}</ul>,
  ol: ({ children, start }) => (
    <ol start={start} className="list-decimal space-y-1.5 pl-5 marker:font-semibold marker:text-accent-ink">
      {children}
    </ol>
  ),
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noreferrer" className="font-medium text-brand underline underline-offset-2">
      {children}
    </a>
  ),
  code: ({ children }) => <code className="rounded bg-brand-50 px-1.5 py-0.5 font-mono text-[0.9em]">{children}</code>,
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-lg border border-line bg-canvas p-3 text-sm leading-6 [&_code]:bg-transparent [&_code]:p-0">
      {children}
    </pre>
  ),
  blockquote: ({ children }) => <blockquote className="border-l-4 border-accent pl-3 text-muted">{children}</blockquote>,
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b border-line-strong px-3 py-1.5 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border-b border-line px-3 py-1.5">{children}</td>,
}

/**
 * The model's answer as formatted text. react-markdown never renders raw HTML, and images are dropped so an
 * answer can't make the browser call an outside address.
 */
export function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-3 break-words [&>:first-child]:mt-0">
      <Markdown remarkPlugins={[remarkGfm]} components={components} disallowedElements={['img']}>
        {text}
      </Markdown>
    </div>
  )
}
