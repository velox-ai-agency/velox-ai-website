import { useState, useRef, useEffect } from 'react'

const API_URL = 'https://api.veloxai.work/api/chat/3a499ca4-c6cc-4756-bec0-1ef380907ed2'

interface Option {
  title: string
  value: string
}

interface InteractiveData {
  mode: 'buttons' | 'list'
  options: Option[]
}

interface Message {
  role: 'user' | 'assistant'
  text: string
  interactive?: InteractiveData
}

const ChatWidget = () => {
  const [isOpen, setIsOpen] = useState(false)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [showInput, setShowInput] = useState(true)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const sendMessage = async (text: string) => {
    if (!text.trim() || loading) return

    const userMessage: Message = { role: 'user', text: text.trim() }
    setMessages(prev => [...prev, userMessage])
    setInput('')
    setLoading(true)
    setShowInput(false)

    try {
      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: userMessage.text }),
      })
      const data = await res.json()
      
      const assistantMessage: Message = {
        role: 'assistant',
        text: data.reply || data.text || 'عذراً، لم أستجب لرد.',
        interactive: data.interactive,
      }
      setMessages(prev => [...prev, assistantMessage])
      
      // Show input only if no interactive buttons
      if (!data.interactive) {
        setShowInput(true)
      }
    } catch {
      setMessages(prev => [...prev, { role: 'assistant', text: 'عذراً، حدث خطأ في الاتصال. حاول مرة أخرى.' }])
      setShowInput(true)
    } finally {
      setLoading(false)
    }
  }

  const handleOptionClick = (option: Option) => {
    // Show user selection as message
    const userMessage: Message = { role: 'user', text: option.title }
    setMessages(prev => [...prev, userMessage])
    
    // Send the value to the API
    sendMessage(option.value)
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  return (
    <>
      {/* ─── Floating Toggle Button ─── */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={`fixed bottom-6 left-6 z-[9999] w-14 h-14 rounded-full flex items-center justify-center shadow-lg transition-all duration-300 hover:scale-110 active:scale-95 ${
          isOpen
            ? 'bg-dark-lighter border-2 border-primary'
            : 'btn-primary'
        }`}
        aria-label={isOpen ? 'إغلاق المحادثة' : 'فتح المحادثة'}
      >
        {isOpen ? (
          <svg xmlns="http://www.w3.org/2000/svg" className="w-6 h-6 text-primary" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        ) : (
          <svg xmlns="http://www.w3.org/2000/svg" className="w-6 h-6 text-dark" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
          </svg>
        )}
      </button>

      {/* ─── Chat Window ─── */}
      {isOpen && (
        <div className="fixed bottom-24 left-6 z-[9999] w-[370px] max-w-[calc(100vw-3rem)] h-[520px] max-h-[calc(100vh-8rem)] glass-card rounded-2xl flex flex-col overflow-hidden shadow-2xl shadow-black/40">
          {/* Header */}
          <div className="px-4 py-3 bg-gradient-to-l from-primary to-primary-dark flex items-center gap-3 shrink-0">
            <div className="w-9 h-9 rounded-full bg-dark flex items-center justify-center">
              <svg xmlns="http://www.w3.org/2000/svg" className="w-5 h-5 text-primary" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15.3M14.25 3.104c.251.023.501.05.75.082M19.8 15.3l-1.57.393A9.065 9.065 0 0112 15a9.065 9.065 0 00-6.23.693L5 14.5m14.8.8l1.402 1.402c1.232 1.232.65 3.318-1.067 3.611A48.309 48.309 0 0112 21c-2.773 0-5.491-.235-8.135-.687-1.718-.293-2.3-2.379-1.067-3.61L5 14.5" />
              </svg>
            </div>
            <div className="flex-1">
              <h3 className="text-dark font-bold text-sm leading-tight">Velox AI</h3>
              <p className="text-dark/60 text-xs">مساعدك الذكي — أونلاين</p>
            </div>
            <div className="w-2 h-2 bg-green-400 rounded-full animate-pulse" />
          </div>

          {/* Messages Area */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {messages.length === 0 && (
              <div className="text-center text-white/50 text-sm mt-16">
                <div className="text-4xl mb-4">👋</div>
                <p className="font-bold text-white/70 mb-1">مرحباً!</p>
                <p>اسألني أي شيء عن Velox AI<br />وأنا هرد عليك فوراً</p>
              </div>
            )}

            {messages.map((msg, i) => (
              <div key={i}>
                <div
                  className={`flex ${msg.role === 'user' ? 'justify-start' : 'justify-end'}`}
                >
                  <div
                    className={`max-w-[80%] px-3.5 py-2.5 rounded-2xl text-sm leading-relaxed whitespace-pre-wrap break-words ${
                      msg.role === 'user'
                        ? 'bg-primary text-dark rounded-br-sm font-medium'
                        : 'bg-dark-card text-white border border-primary/20 rounded-bl-sm'
                    }`}
                  >
                    {msg.text}
                  </div>
                </div>
                
                {/* Render interactive options */}
                {msg.interactive && msg.interactive.options && (
                  <div className={`mt-2 flex flex-col gap-1.5 ${msg.role === 'assistant' ? 'items-end' : 'items-start'}`}>
                    {msg.interactive.options.map((option, idx) => (
                      <button
                        key={idx}
                        onClick={() => handleOptionClick(option)}
                        disabled={loading}
                        className={`px-3 py-2 rounded-xl text-sm font-medium transition-all duration-200 border hover:scale-[1.02] active:scale-[0.98] ${
                          msg.interactive?.mode === 'list'
                            ? 'w-full text-right bg-dark-card border-primary/20 text-white hover:border-primary/60'
                            : 'bg-primary/10 border-primary/30 text-primary hover:bg-primary/20'
                        } disabled:opacity-50 disabled:cursor-not-allowed`}
                      >
                        {option.title}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex justify-end">
                <div className="bg-dark-card border border-primary/20 px-4 py-3 rounded-2xl rounded-bl-sm">
                  <span className="inline-flex gap-1 items-center h-4">
                    <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                    <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                    <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                  </span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Area */}
          {showInput && (
            <div className="p-3 border-t border-primary/10 bg-dark-lighter/50 shrink-0">
              <div className="flex gap-2 items-center">
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="اكتب رسالتك..."
                  disabled={loading}
                  className="flex-1 bg-dark-card border border-primary/20 rounded-xl px-3.5 py-2.5 text-sm text-white placeholder-white/40 focus:outline-none focus:border-primary/60 transition-colors disabled:opacity-50"
                />
                <button
                  onClick={() => sendMessage(input)}
                  disabled={!input.trim() || loading}
                  className="btn-primary px-4 py-2.5 rounded-xl text-dark text-sm font-bold shrink-0 disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:transform-none disabled:hover:shadow-none"
                >
                  إرسال
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  )
}

export default ChatWidget
