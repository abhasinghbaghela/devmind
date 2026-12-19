import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from 'react'
import type { ComponentPropsWithoutRef, FormEvent } from 'react'
import Markdown from 'react-markdown'
import rehypeSanitize from 'rehype-sanitize'
import {
  createConversation,
  deleteConversation,
  listConversations,
  listMessages,
  streamConversationMessage,
} from '../api/devmind'
import type {
  ChatMessage,
  CitationItem,
  Conversation,
} from '../api/devmind'
import { HighlightedCodeBlock } from './ui/CodeHighlight'
import { CheckIcon, CopyIcon, SparklesIcon } from './ui/Icons'
import { SkeletonBlock } from './ui/Primitives'

export interface ChatPanelHandle {
  askQuestion: (promptText: string) => void
}

interface ChatPanelProps {
  token: string
  repoId: string
  repoName: string
  onJumpToCitation: (citation: CitationItem) => void
}

function ChatCodeBlock({
  className,
  children,
}: ComponentPropsWithoutRef<'code'>) {
  const [copied, setCopied] = useState(false)
  const rawText = String(children ?? '')
  const langMatch = /language-([A-Za-z0-9_-]+)/.exec(className ?? '')
  const isMultiline = rawText.includes('\n') || Boolean(langMatch)

  if (!isMultiline) {
    return (
      <code className="rounded border border-white/[0.08] bg-white/[0.05] px-1.5 py-0.5 font-mono text-[11px] text-indigo-200">
        {children}
      </code>
    )
  }

  const language = langMatch?.[1] ?? 'code'

  async function handleCopy() {
    if (!navigator.clipboard?.writeText) return
    await navigator.clipboard.writeText(rawText)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1600)
  }

  return (
    <div className="my-2 overflow-hidden rounded-lg border border-white/[0.09] bg-[#090b10]">
      <div className="flex items-center justify-between border-b border-white/[0.06] bg-white/[0.02] px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
          {language}
        </span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex items-center gap-1 text-[10px] text-zinc-400 hover:text-white cursor-pointer"
        >
          {copied ? (
            <>
              <CheckIcon className="h-3 w-3 text-emerald-400" />
              <span>Copied</span>
            </>
          ) : (
            <>
              <CopyIcon className="h-3 w-3" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <div className="overflow-x-auto p-3">
        <HighlightedCodeBlock code={rawText} language={language} />
      </div>
    </div>
  )
}

const MARKDOWN_COMPONENTS = {
  code: ChatCodeBlock,
  pre: ({ children }: ComponentPropsWithoutRef<'pre'>) => <>{children}</>,
}

export const ChatPanel = forwardRef<ChatPanelHandle, ChatPanelProps>(
  function ChatPanel({ token, repoId, repoName, onJumpToCitation }, ref) {
    const [conversations, setConversations] = useState<Conversation[]>([])
    const [activeConvId, setActiveConvId] = useState<string | null>(null)
    const [messages, setMessages] = useState<ChatMessage[]>([])
    const [loadingHistory, setLoadingHistory] = useState(true)
    const [inputText, setInputText] = useState('')
    const [streaming, setStreaming] = useState(false)
    const [streamingText, setStreamingText] = useState('')
    const [streamingSources, setStreamingSources] = useState<CitationItem[]>([])
    const [error, setError] = useState<string | null>(null)

    const bottomRef = useRef<HTMLDivElement | null>(null)
    const abortRef = useRef<AbortController | null>(null)

    useEffect(() => {
      let cancelled = false

      async function loadInitialConversations() {
        try {
          const convList = await listConversations(token, repoId)
          if (cancelled) return
          setConversations(convList)

          if (convList.length > 0) {
            const firstId = convList[0].id
            setActiveConvId(firstId)
            const history = await listMessages(token, firstId)
            if (!cancelled) {
              setMessages(history)
            }
          }
        } catch (err) {
          if (!cancelled) {
            setError(
              err instanceof Error ? err.message : 'Failed to load chat history',
            )
          }
        } finally {
          if (!cancelled) {
            setLoadingHistory(false)
          }
        }
      }

      void loadInitialConversations()
      return () => {
        cancelled = true
        abortRef.current?.abort()
      }
    }, [token, repoId])

    useEffect(() => {
      bottomRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
    }, [messages, streamingText])

    async function handleSelectConversation(convId: string) {
      if (streaming) return
      setActiveConvId(convId)
      setError(null)
      try {
        const history = await listMessages(token, convId)
        setMessages(history)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load messages')
      }
    }

    function handleNewChat() {
      if (streaming) return
      setActiveConvId(null)
      setMessages([])
      setError(null)
    }

    async function handleDeleteConversation() {
      if (!activeConvId || streaming) return
      const targetId = activeConvId
      setError(null)
      try {
        await deleteConversation(token, targetId)
        const remaining = conversations.filter((c) => c.id !== targetId)
        setConversations(remaining)
        if (remaining.length > 0) {
          setActiveConvId(remaining[0].id)
          const history = await listMessages(token, remaining[0].id)
          setMessages(history)
        } else {
          setActiveConvId(null)
          setMessages([])
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Failed to delete conversation',
        )
      }
    }

    const submitQuestion = useCallback(
      async (rawQuestion: string) => {
        const question = rawQuestion.trim()
        if (!question || streaming) return

        setError(null)
        setStreaming(true)
        setStreamingText('')
        setStreamingSources([])

        let convId = activeConvId
        try {
          if (!convId) {
            const created = await createConversation(
              token,
              repoId,
              question.slice(0, 80),
            )
            convId = created.id
            setActiveConvId(convId)
            setConversations((prev) => [created, ...prev])
          }

          const optimisticUserMsg: ChatMessage = {
            id: `temp-user-${Date.now()}`,
            conversation_id: convId,
            role: 'user',
            content: question,
            citations_json: null,
            created_at: new Date().toISOString(),
          }
          setMessages((prev) => [...prev, optimisticUserMsg])

          const controller = new AbortController()
          abortRef.current = controller
          let accumulated = ''

          await streamConversationMessage(
            token,
            convId,
            question,
            {
              onSources: (sources) => {
                setStreamingSources(sources)
              },
              onToken: (text) => {
                accumulated += text
                setStreamingText(accumulated)
              },
              onDone: ({ message_id, citations }) => {
                const finalAssistant: ChatMessage = {
                  id: message_id,
                  conversation_id: convId!,
                  role: 'assistant',
                  content: accumulated.trim(),
                  citations_json: citations,
                  created_at: new Date().toISOString(),
                }
                setMessages((prev) => [...prev, finalAssistant])
                setStreamingText('')
                setStreamingSources([])
              },
            },
            controller.signal,
          )
        } catch (err) {
          if (!(err instanceof DOMException && err.name === 'AbortError')) {
            setError(err instanceof Error ? err.message : 'AI request failed')
          }
          setStreamingText('')
          setStreamingSources([])
        } finally {
          setStreaming(false)
          abortRef.current = null
        }
      },
      [activeConvId, repoId, streaming, token],
    )

    useImperativeHandle(
      ref,
      () => ({
        askQuestion(promptText: string) {
          void submitQuestion(promptText)
        },
      }),
      [submitQuestion],
    )

    function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
      event.preventDefault()
      const current = inputText
      if (!current.trim() || streaming) return
      setInputText('')
      void submitQuestion(current)
    }

    const suggestedPrompts = [
      `Summarize the overall architecture of ${repoName}.`,
      'Trace the primary execution flow from entry point to core logic.',
      'Which modules carry the highest complexity or coupling risk?',
    ]

    return (
      <section className="flex flex-col rounded-xl border border-white/[0.08] bg-[#12151c] p-4 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-indigo-500/30 bg-indigo-500/10 text-indigo-300">
              <SparklesIcon className="h-3.5 w-3.5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">Ask DevMind AI</h3>
              <p className="text-[11px] text-zinc-400">
                Grounded RAG responses with verified source citations for {repoName}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {conversations.length > 0 && (
              <select
                aria-label="Conversation history"
                value={activeConvId ?? ''}
                onChange={(e) => {
                  const val = e.target.value
                  if (val) {
                    void handleSelectConversation(val)
                  }
                }}
                disabled={streaming}
                className="max-w-[200px] rounded-lg border border-white/[0.1] bg-[#090b10] px-2.5 py-1 text-xs text-zinc-200 focus:border-indigo-400/60 focus:outline-none"
              >
                {!activeConvId && <option value="">New Chat</option>}
                {conversations.map((conv) => (
                  <option key={conv.id} value={conv.id}>
                    {conv.title}
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              onClick={handleNewChat}
              disabled={streaming}
              className="rounded-lg border border-white/[0.09] bg-white/[0.03] px-2.5 py-1 text-xs text-zinc-300 transition hover:bg-white/[0.08] disabled:opacity-50 cursor-pointer"
            >
              + New Chat
            </button>

            {activeConvId && (
              <button
                type="button"
                onClick={() => void handleDeleteConversation()}
                disabled={streaming}
                className="rounded-lg border border-rose-500/25 px-2.5 py-1 text-xs text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50 cursor-pointer"
              >
                Delete
              </button>
            )}
          </div>
        </div>

        <div className="mt-3 h-[390px] space-y-3 overflow-y-auto rounded-xl border border-white/[0.05] bg-[#090b10] p-4">
          {loadingHistory && (
            <div className="space-y-2.5">
              <SkeletonBlock className="h-12 w-2/3" />
              <SkeletonBlock className="ml-auto h-10 w-1/2" />
            </div>
          )}

          {!loadingHistory && messages.length === 0 && !streaming && (
            <div className="flex h-full flex-col justify-center space-y-4">
              <div className="space-y-1 text-center">
                <p className="text-xs font-medium text-zinc-200">
                  Ask anything about <span className="font-mono text-indigo-300">{repoName}</span>
                </p>
                <p className="text-[11px] text-zinc-500">
                  Try a starter question below or click <span className="text-indigo-300">Explain with AI</span> on any AST symbol above.
                </p>
              </div>
              <div className="mx-auto grid max-w-2xl gap-2 sm:grid-cols-3">
                {suggestedPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void submitQuestion(prompt)}
                    className="rounded-lg border border-white/[0.08] bg-[#12151c] p-2.5 text-left text-[11px] leading-relaxed text-zinc-300 transition hover:border-indigo-500/40 hover:text-white cursor-pointer"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`rounded-xl p-3.5 text-xs leading-relaxed ${
                msg.role === 'user'
                  ? 'ml-10 border border-indigo-500/30 bg-indigo-600/15 text-indigo-100'
                  : 'mr-4 border border-white/[0.07] bg-[#12151c] text-zinc-200'
              }`}
            >
              <div className="mb-1.5 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                <span>{msg.role === 'user' ? 'You' : 'DevMind AI'}</span>
              </div>

              {msg.role === 'user' ? (
                <p className="whitespace-pre-wrap">{msg.content}</p>
              ) : (
                <div className="space-y-2 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4">
                  <Markdown
                    rehypePlugins={[rehypeSanitize]}
                    components={MARKDOWN_COMPONENTS}
                  >
                    {msg.content}
                  </Markdown>
                </div>
              )}

              {msg.citations_json && msg.citations_json.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-white/[0.06] pt-2.5">
                  <span className="mr-1 text-[10px] font-medium uppercase tracking-wider text-zinc-500">
                    Sources:
                  </span>
                  {msg.citations_json.map((cit, idx) => (
                    <button
                      key={`${cit.file_id}-${cit.start_line}-${idx}`}
                      type="button"
                      onClick={() => onJumpToCitation(cit)}
                      className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300 transition hover:bg-emerald-500/20 cursor-pointer"
                    >
                      {cit.file_path}:{cit.start_line}-{cit.end_line}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}

          {streaming && (
            <div className="mr-4 rounded-xl border border-indigo-500/30 bg-[#12151c] p-3.5 text-xs text-zinc-200">
              <div className="mb-1.5 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-indigo-400" />
                <span>DevMind AI (Streaming...)</span>
              </div>
              {streamingText ? (
                <div className="space-y-2 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4">
                  <Markdown
                    rehypePlugins={[rehypeSanitize]}
                    components={MARKDOWN_COMPONENTS}
                  >
                    {streamingText}
                  </Markdown>
                </div>
              ) : (
                <p className="text-zinc-400">Searching codebase &amp; thinking...</p>
              )}

              {streamingSources.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-white/[0.06] pt-2.5">
                  <span className="mr-1 text-[10px] font-medium uppercase tracking-wider text-zinc-500">
                    Retrieved:
                  </span>
                  {streamingSources.map((src, idx) => (
                    <button
                      key={`${src.file_id}-${src.start_line}-${idx}`}
                      type="button"
                      onClick={() => onJumpToCitation(src)}
                      className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 font-mono text-[11px] text-indigo-300 cursor-pointer"
                    >
                      {src.file_path}:{src.start_line}-{src.end_line}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {error && (
          <p className="mt-2.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {error}
          </p>
        )}

        <form onSubmit={handleFormSubmit} className="mt-3 flex gap-2">
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            disabled={streaming}
            placeholder="Ask how this codebase works..."
            className="flex-1 rounded-lg border border-white/[0.1] bg-[#090b10] px-3.5 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-indigo-400/60 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={streaming || !inputText.trim()}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50 cursor-pointer"
          >
            {streaming ? 'Streaming...' : 'Ask AI'}
          </button>
        </form>
      </section>
    )
  },
)
