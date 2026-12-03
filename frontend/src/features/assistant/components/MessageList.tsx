import { useEffect, useRef, useState } from 'react'
import { Bot, Check, Copy } from 'lucide-react'
import { Spinner } from '@/shared/ui/Spinner'
import { AnswerText } from './AnswerText'

export interface DisplayMessage {
  key: string
  role: 'User' | 'Assistant'
  content: string
}

function BotAvatar() {
  return (
    <span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-soft text-accent-ink max-sm:hidden">
      <Bot className="size-4" aria-hidden />
    </span>
  )
}

function CopyAnswer({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  return (
    <button
      type="button"
      // Clipboard access can be refused; the button then simply stays as it was.
      onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true), () => {})}
      className="mt-1 inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2 text-xs font-medium text-muted hover:bg-canvas hover:text-ink sm:min-h-8"
    >
      {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
      {copied ? 'Copied' : 'Copy answer'}
    </button>
  )
}

/** The conversation, oldest first. While waiting, the question shows straight away with a "thinking" line under it. */
export function MessageList({ messages, thinking }: { messages: DisplayMessage[]; thinking: boolean }) {
  const list = useRef<HTMLDivElement>(null)

  // Move only the chat box (scrollIntoView would drag the whole page). A new answer is shown from its first
  // line; a new question is followed to the bottom.
  useEffect(() => {
    const box = list.current?.parentElement
    const last = list.current?.lastElementChild
    if (!box || !last) return
    if (!thinking && messages.at(-1)?.role === 'Assistant') {
      box.scrollTop += last.getBoundingClientRect().top - box.getBoundingClientRect().top - 16
    } else {
      box.scrollTop = box.scrollHeight
    }
  }, [messages.length, thinking])

  return (
    <div ref={list} className="mx-auto max-w-3xl space-y-6" role="log" aria-label="Messages" aria-live="polite">
      {messages.map((m) =>
        m.role === 'User' ? (
          <div key={m.key} className="flex justify-end">
            <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-[15px] leading-relaxed break-words whitespace-pre-wrap text-white">
              <span className="sr-only">You: </span>
              {m.content}
            </div>
          </div>
        ) : (
          <div key={m.key} className="flex gap-3">
            <BotAvatar />
            <div className="min-w-0 flex-1 text-[15px] leading-7 text-ink">
              <span className="sr-only">Assistant: </span>
              <AnswerText text={m.content} />
              <CopyAnswer text={m.content} />
            </div>
          </div>
        ),
      )}
      {thinking && (
        <div className="flex items-center gap-3 text-sm text-muted">
          <BotAvatar />
          <Spinner className="size-4" />
          Thinking…
        </div>
      )}
    </div>
  )
}
