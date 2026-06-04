import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Navbar } from '../../components/layout/Navbar';
import { Button } from '../../components/ui/Button';
import { SceneIntro } from '../../components/scenario/SceneIntro';
import { ChatBubble } from '../../components/scenario/ChatBubble';
import { ScenarioVisual } from '../../components/scenario/ScenarioVisual';
import { TimerCountdown } from '../../components/scenario/TimerCountdown';
import { useRecorder } from '../../hooks/useRecorder';
import { scenarioService } from '../../services/scenarioService';
import { showToast } from '../../components/ui/Toast';
import type { ScenarioSummary, CreateSessionResponse, OpeningScore, TurnFeedback } from '../../types/scenario';

interface Message { role: 'user' | 'ai'; content: string }
type Phase = 'loading' | 'intro' | 'chat' | 'input';

export default function ScenarioPlayPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isRecording, startRecording, stopRecording } = useRecorder();

  const [phase, setPhase] = useState<Phase>('loading');
  const [scenario, setScenario] = useState<ScenarioSummary | null>(null);
  const [session, setSession] = useState<CreateSessionResponse | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [sending, setSending] = useState(false);
  const [userInput, setUserInput] = useState('');
  const [openingScore, setOpeningScore] = useState<OpeningScore | null>(null);
  const [timerExpired, setTimerExpired] = useState(false);
  const [isFirstMessage, setIsFirstMessage] = useState(true);
  const [turnFeedback, setTurnFeedback] = useState<TurnFeedback | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!id) return;
    Promise.all([
      scenarioService.list(),
      scenarioService.createSession(id),
    ]).then(([scenarios, sess]) => {
      const found = scenarios.find((s) => s.id === id) ?? null;
      setScenario(found);
      setSession(sess);
      if (sess.llm_opening_line) {
        setMessages([{ role: 'ai', content: sess.llm_opening_line }]);
      }
      setPhase('intro');
    }).catch(() => {
      showToast('Không thể tải kịch bản', 'error');
      navigate('/scenarios');
    });
  }, [id, navigate]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleTimerExpire = async () => {
    setTimerExpired(true);
    if (!isFirstMessage || !session) return;
    setSending(true);
    try {
      const res = await scenarioService.chat(session.session_id, '');
      setMessages((prev) => [...prev, { role: 'ai', content: res.reply }]);
    } catch {
      // silent — timer-triggered LLM entry
    } finally {
      setSending(false);
    }
  };

  const handleRecord = async () => {
    if (isRecording) {
      const blob = await stopRecording();
      if (!blob || !session) return;
      setSending(true);
      try {
        const { audio_id, transcript } = await scenarioService.uploadForTranscript(blob);
        if (!transcript.trim()) {
          showToast('Không nhận diện được giọng nói. Vui lòng thử lại.', 'error');
          return;
        }
        // audio_quality warnings surfaced via toast if present (non-blocking)
        const msg = transcript.trim();
        setMessages((prev) => [...prev, { role: 'user', content: msg }]);
        const res = await scenarioService.chat(session.session_id, msg, audio_id);
        setMessages((prev) => [...prev, { role: 'ai', content: res.reply }]);
        if (isFirstMessage && res.opening_score) {
          setOpeningScore(res.opening_score);
        }
        setIsFirstMessage(false);
        if (res.timer_expired) setTimerExpired(true);
        if (res.turn_feedback) setTurnFeedback(res.turn_feedback);
      } catch (err: unknown) {
        const resp = (err as { response?: { status?: number; data?: { detail?: { feedback_vi?: string } } } })?.response;
        if (resp?.status === 422 && resp?.data?.detail?.feedback_vi) {
          showToast(resp.data.detail.feedback_vi, 'error');
        } else {
          showToast('Ghi âm hoặc gửi tin nhắn thất bại', 'error');
        }
      } finally {
        setSending(false);
      }
    } else {
      await startRecording();
    }
  };

  const [inputText, setInputText] = useState('');

  const handleSend = async () => {
    if (!inputText.trim() || !session || sending) return;
    const msg = inputText.trim();
    setInputText('');
    setMessages((prev) => [...prev, { role: 'user', content: msg }]);
    setSending(true);
    try {
      const res = await scenarioService.chat(session.session_id, msg);
      setMessages((prev) => [...prev, { role: 'ai', content: res.reply }]);
      if (isFirstMessage && res.opening_score) {
        setOpeningScore(res.opening_score);
      }
      setIsFirstMessage(false);
      if (res.timer_expired) setTimerExpired(true);
      if (res.turn_feedback) setTurnFeedback(res.turn_feedback);
    } catch {
      showToast('Gửi tin nhắn thất bại', 'error');
    } finally {
      setSending(false);
    }
  };

  const handleDone = async () => {
    if (!session) return;
    if (scenario?.group === 'A') {
      setPhase('input');
      return;
    }
    await submitDone(null);
  };

  const submitDone = async (input: string | null) => {
    if (!session) return;
    setSending(true);
    try {
      const res = await scenarioService.done(session.session_id, input);
      navigate(`/scenarios/${id}/result?session=${session.session_id}`, {
        state: {
          result: res,
          scenarioTitle: scenario?.title_vi ?? id ?? 'Kịch bản',
          scenarioId: id,
          sessionId: session.session_id,
        },
      });
    } catch {
      showToast('Không lấy được kết quả', 'error');
    } finally {
      setSending(false);
    }
  };

  if (phase === 'loading') {
    return (
      <div className="scene-shell">
        <Navbar />
        <ScenarioPreparingPage />
      </div>
    );
  }

  if (phase === 'intro' && session) {
    return (
      <div className="scene-shell">
        <Navbar />
        <SceneIntro
          items={session.scene_intro}
          scenario={scenario}
          onReady={() => setPhase('chat')}
        />
      </div>
    );
  }

  if (phase === 'input') {
    return (
      <div className="min-h-screen bg-gray-50">
        <Navbar />
        <div className="max-w-lg mx-auto px-4 py-16 text-center">
          <h2 className="text-xl font-bold text-gray-800 mb-4">Tốt lắm! Bạn đã hoàn thành hội thoại.</h2>
          <p className="text-gray-600 mb-6 text-lg">
            {scenario?.id === 'SC01' ? 'Bạn sẽ đi như thế nào đến điểm đến?' :
             scenario?.id === 'SC03' ? 'Bạn sẽ làm món gì cho khách?' :
             'Ghi lại thông tin bạn nhận được:'}
          </p>
          <textarea
            value={userInput}
            onChange={(e) => setUserInput(e.target.value)}
            rows={4}
            placeholder="Ghi bằng tiếng Việt hoặc tiếng Nhật..."
            className="w-full px-4 py-3 border border-gray-300 rounded-xl text-base outline-none
              focus:border-blue-500 focus:ring-2 focus:ring-blue-100 resize-none mb-4"
          />
          <p className="text-xs text-gray-400 mb-4">
            💡 Ghi bằng tiếng Việt hoặc tiếng Nhật đều được
          </p>
          <Button
            size="lg"
            onClick={() => submitDone(userInput)}
            loading={sending}
            disabled={!userInput.trim()}
          >
            ✓ XÁC NHẬN
          </Button>
        </div>
      </div>
    );
  }

  // Chat phase
  return (
    <div className="conversation-room">
      <Navbar />
      <div className="conversation-layout">
        {/* Left: Visual */}
        <aside className="conversation-briefing-panel">
          <div className="conversation-briefing-heading">
            <span>Scene Briefing</span>
            <h2>{scenario?.title_vi}</h2>
            <p>{scenario?.llm_speaks_first ? 'AI sẽ mở đầu hội thoại' : 'Bạn sẽ mở đầu hội thoại'}</p>
          </div>
          {session?.runtime_display && scenario && (
            <ScenarioVisual
              runtimeDisplay={session.runtime_display}
              scenarioId={scenario.id}
            />
          )}
          {scenario?.timer_seconds && !timerExpired && isFirstMessage && (
            <div className="mt-4">
              <TimerCountdown
                seconds={scenario.timer_seconds}
                onExpire={handleTimerExpire}
              />
            </div>
          )}
          {timerExpired && (
            <div className="conversation-alert conversation-alert--expired">
              <span className="conversation-alert-icon" aria-hidden="true" />
              Hết giờ chào khách
            </div>
          )}
          {openingScore && (
            <div className="conversation-alert conversation-alert--score">
              <p>Câu mở đầu: {openingScore.score} điểm</p>
              <span>{openingScore.feedback_vi}</span>
            </div>
          )}
          {turnFeedback && (
            <div className="conversation-alert conversation-alert--score mt-3 text-left">
              <p className="font-medium text-sm mb-1">Phản hồi lượt vừa nói</p>
              <p className="text-xs">
                Giao tiếp: {Math.round(turnFeedback.semantic_score * 100)}/100
                {turnFeedback.semantic_ok ? ' ✅' : ' ⚠️'}
              </p>
              {turnFeedback.prosody_score != null && (
                <p className="text-xs">
                  Ngữ điệu: {Math.round(turnFeedback.prosody_score * 100)}/100
                  {turnFeedback.low_confidence ? ' (độ tin cậy thấp)' : ''}
                </p>
              )}
              <p className="text-xs mt-1 text-gray-600">{turnFeedback.semantic_feedback_vi}</p>
              {turnFeedback.prosody_feedback_vi && (
                <p className="text-xs text-gray-600">{turnFeedback.prosody_feedback_vi}</p>
              )}
            </div>
          )}
        </aside>

        {/* Right: Chat */}
        <section className="conversation-chat-panel">
          {/* Header */}
          <div className="conversation-header">
            <div className="conversation-title-group">
              <span className="conversation-status-pill">AI sẵn sàng</span>
              <h2>{scenario?.title_vi}</h2>
              <p>{scenario?.level} · {messages.length} tin nhắn</p>
            </div>
            <button className="conversation-finish-button" onClick={handleDone} disabled={sending}>
              Xong
            </button>
          </div>

          {/* Messages */}
          <div className="conversation-messages">
            {messages.length === 0 && !sending ? (
              <ConversationEmptyState />
            ) : (
              messages.map((m, i) => (
                <ChatBubble key={i} role={m.role} content={m.content} />
              ))
            )}
            {sending && (
              <div className="conversation-typing">
                <div className="chat-avatar chat-avatar--ai" aria-hidden="true">
                  <span />
                  <span />
                </div>
                <div className="conversation-typing-bubble">
                  {[0,1,2].map((i) => (
                    <span key={i} style={{ animationDelay: `${i * 0.15}s` }} />
                  ))}
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Input */}
          <div className="conversation-input-bar">
            <div className="conversation-input-shell">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && handleSend()}
                placeholder="Nhập hoặc ghi âm tiếng Nhật..."
                disabled={sending}
                className="conversation-input"
              />
              <button className="conversation-send-button" onClick={handleSend} disabled={!inputText.trim() || sending}>
                Gửi
              </button>
              <button
                onClick={handleRecord}
                className={`conversation-mic-button ${isRecording ? 'conversation-mic-button--active' : ''}`}
                aria-label={isRecording ? 'Dừng ghi âm' : 'Bắt đầu ghi âm'}
              >
                <span aria-hidden="true" />
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

function ConversationEmptyState() {
  return (
    <div className="conversation-empty-state">
      <div className="conversation-empty-visual" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
      <div className="scene-audio-wave" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
        <span />
      </div>
      <h3>AI đã sẵn sàng luyện hội thoại</h3>
      <p>Hãy bắt đầu bằng cách nhập hoặc ghi âm câu tiếng Nhật đầu tiên của bạn.</p>
    </div>
  );
}

function ScenarioPreparingPage() {
  return (
    <div className="scene-intro-page scene-intro-page--loading">
      <span className="scene-particle scene-particle--one" aria-hidden="true" />
      <span className="scene-particle scene-particle--two" aria-hidden="true" />
      <section className="scene-intro-card scene-intro-card--loading" aria-labelledby="scene-loading-title">
        <div className="scene-visual" aria-hidden="true">
          <div className="scene-visual-sky" />
          <div className="scene-visual-sign">
            <span />
            <span />
          </div>
          <div className="scene-visual-main">
            <span />
            <span />
            <span />
          </div>
          <div className="scene-visual-path" />
          <div className="scene-ai-core">
            <span />
            <span />
            <span />
          </div>
        </div>
        <div className="scene-intro-content">
          <span className="scene-subtitle">会話の準備</span>
          <h1 id="scene-loading-title">AI đang chuẩn bị hội thoại</h1>
          <p className="scene-description">
            Đang mở bối cảnh, tạo phiên luyện nói và sắp xếp nhịp hội thoại cho bạn.
          </p>
          <div className="scene-audio-wave" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
        </div>
      </section>
    </div>
  );
}
