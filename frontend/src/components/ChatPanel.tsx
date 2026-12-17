import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from 'react'
import type { FormEvent } from 'react'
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

export interface ChatPanelHandle {
  askQuestion: (promptText: string) => void
}

interface ChatPanelProps {
  token: string
  repoId: string
  repoName: string
  onJumpToCitation: (citation: CitationItem) => void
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

    return (
      <section className="flex flex-col rounded-xl border border-slate-800 bg-slate-900 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Ask DevMind AI
            </h3>
            <p className="text-[11px] text-slate-400">
              Grounded answers with verified citations for {repoName}
            </p>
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
                className="max-w-[180px] rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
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
              className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
            >
              + New Chat
            </button>

            {activeConvId && (
              <button
                type="button"
                onClick={() => void handleDeleteConversation()}
                disabled={streaming}
                className="rounded-lg border border-rose-500/30 px-2.5 py-1 text-xs text-rose-400 hover:bg-rose-500/10 disabled:opacity-50 cursor-pointer"
              >
                Delete
              </button>
            )}
          </div>
        </div>

        <div className="mt-3 h-[380px] space-y-3 overflow-y-auto rounded-lg bg-slate-950 p-3">
          {loadingHistory && (
            <p className="text-xs text-slate-400">Loading conversations...</p>
          )}

          {!loadingHistory && messages.length === 0 && !streaming && (
            <div className="space-y-2 text-xs text-slate-400">
              <p>
                Ask anything about <span className="text-slate-200">{repoName}</span>,
                or click <span className="text-indigo-300">Explain</span> next to any AST
                symbol.
              </p>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`rounded-lg p-3 text-xs leading-relaxed ${
                msg.role === 'user'
                  ? 'ml-8 bg-indigo-600/20 border border-indigo-500/30 text-indigo-100'
                  : 'mr-4 bg-slate-900 border border-slate-800 text-slate-200'
              }`}
            >
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {msg.role === 'user' ? 'You' : 'DevMind AI'}
              </div>

              {msg.role === 'user' ? (
                <p className="whitespace-pre-wrap">{msg.content}</p>
              ) : (
                <div className="space-y-2 [&_code]:rounded [&_code]:bg-slate-800 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-slate-950 [&_pre]:p-2.5 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4">
                  <Markdown rehypePlugins={[rehypeSanitize]}>
                    {msg.content}
                  </Markdown>
                </div>
              )}

              {msg.citations_json && msg.citations_json.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-800 pt-2">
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
            <div className="mr-4 rounded-lg border border-indigo-500/30 bg-slate-900 p-3 text-xs text-slate-200">
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                DevMind AI (Streaming...)
              </div>
              {streamingText ? (
                <div className="space-y-2 [&_code]:rounded [&_code]:bg-slate-800 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-slate-950 [&_pre]:p-2.5">
                  <Markdown rehypePlugins={[rehypeSanitize]}>
                    {streamingText}
                  </Markdown>
                </div>
              ) : (
                <p className="text-slate-400">Searching codebase &amp; thinking...</p>
              )}

              {streamingSources.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-800 pt-2">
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
          <p className="mt-2 rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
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
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none disabled:opacity-50"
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
