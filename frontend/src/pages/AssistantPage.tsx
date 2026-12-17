import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Bot, Database, Loader2, MessageSquarePlus, Send, Sparkles, Trash2, User } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Badge, Card, Textarea } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { api, ApiError } from "@/services/api";
import type { ChatMessage } from "@/types";
import { cn } from "@/utils/cn";

/** Minimal, safe renderer for the assistant's markdown subset (**bold**, *italic*, "- " bullets). No HTML injection. */
function RichText({ text }: { text: string }) {
  const inline = (s: string, key: string) =>
    s.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**")) return <strong key={`${key}-${i}`} className="font-semibold">{part.slice(2, -2)}</strong>;
      if (part.startsWith("*") && part.endsWith("*") && part.length > 2) return <em key={`${key}-${i}`}>{part.slice(1, -1)}</em>;
      return <React.Fragment key={`${key}-${i}`}>{part}</React.Fragment>;
    });
  const blocks = text.split(/\n{2,}/);
  return (
    <div className="space-y-2.5">
      {blocks.map((block, bi) => {
        const lines = block.split("\n");
        const bullets = lines.filter((l) => l.startsWith("- "));
        const intro = lines.filter((l) => !l.startsWith("- "));
        return (
          <div key={bi}>
            {intro.length > 0 && <p>{intro.map((l, li) => <React.Fragment key={li}>{li > 0 && <br />}{inline(l, `${bi}-${li}`)}</React.Fragment>)}</p>}
            {bullets.length > 0 && (
              <ul className="mt-1 space-y-1 pl-1">
                {bullets.map((b, i) => <li key={i} className="flex gap-2"><span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-current opacity-60" /><span>{inline(b.slice(2), `${bi}-b${i}`)}</span></li>)}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  );
}

const KIND_LABEL = {
  personal: { text: "Based on your records", icon: Database, variant: "default" },
  educational: { text: "General education", icon: BookOpen, variant: "secondary" },
  mixed: { text: "Education + your data", icon: BookOpen, variant: "default" },
  general: { text: "FinPilot assistant", icon: Bot, variant: "secondary" },
} as const;

function Message({ m, onSuggest }: { m: ChatMessage; onSuggest: (q: string) => void }) {
  if (m.role === "user") {
    return (
      <div className="flex justify-end gap-2.5">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm text-primary-foreground">{m.content}</div>
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-secondary"><User className="h-4 w-4 text-muted-foreground" /></span>
      </div>
    );
  }
  const kind = KIND_LABEL[m.kind ?? "general"];
  return (
    <div className="flex gap-2.5">
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-navy-900"><Sparkles className="h-4 w-4 text-emerald-300" /></span>
      <div className="min-w-0 max-w-[85%] space-y-2">
        <div className="rounded-2xl rounded-tl-md border bg-card px-4 py-3 text-sm leading-relaxed shadow-card">
          <Badge variant={kind.variant} className="mb-2"><kind.icon className="h-3 w-3" /> {kind.text}</Badge>
          <RichText text={m.content} />
          {m.cards && m.cards.length > 0 && (
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
              {m.cards.map((c) => (
                <div key={c.label} className="rounded-lg bg-secondary/70 px-3 py-2">
                  <p className="text-[11px] text-muted-foreground">{c.label}</p>
                  <p className={cn("tabular text-sm font-semibold", c.tone === "positive" && "text-positive", c.tone === "negative" && "text-negative")}>{c.value}</p>
                </div>
              ))}
            </div>
          )}
          {(m.sources?.length || m.disclaimer) && (
            <div className="mt-3 space-y-0.5 border-t pt-2 text-[11px] text-muted-foreground">
              {m.sources && m.sources.length > 0 && <p>Sources: {m.sources.join(" · ")}</p>}
              {m.disclaimer && <p>{m.disclaimer}</p>}
            </div>
          )}
        </div>
        {m.suggestions && m.suggestions.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {m.suggestions.map((s) => (
              <button key={s} onClick={() => onSuggest(s)} className="rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground">{s}</button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function AssistantPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [conversationId, setConversationId] = React.useState<number | null>(null);
  const [messages, setMessages] = React.useState<ChatMessage[]>([]);
  const [input, setInput] = React.useState("");
  const [sending, setSending] = React.useState(false);
  const [deleting, setDeleting] = React.useState<number | null>(null);
  const endRef = React.useRef<HTMLDivElement>(null);
  const { data: suggestions } = useQuery({ queryKey: ["assistant", "suggestions"], queryFn: api.assistant.suggestions, staleTime: Infinity });
  const { data: conversations = [] } = useQuery({ queryKey: ["assistant", "conversations"], queryFn: api.assistant.conversations });

  // Braces matter: modern browsers return a Promise from scrollIntoView, and React would treat it as a cleanup.
  React.useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const open = async (id: number) => {
    try {
      const c = await api.assistant.conversation(id);
      setConversationId(c.id);
      setMessages(c.messages);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Couldn't open that conversation.");
    }
  };

  const send = async (text: string) => {
    const q = text.trim();
    if (!q || sending) return;
    if (q.length > 500) return toast.error("Please keep questions under 500 characters.");
    setInput("");
    setSending(true);
    const optimistic: ChatMessage = { id: -Date.now(), role: "user", content: q, created_at: new Date().toISOString() };
    setMessages((m) => [...m, optimistic]);
    try {
      const r = await api.assistant.chat(q, conversationId);
      setConversationId(r.conversation_id);
      setMessages((m) => [...m.filter((x) => x.id !== optimistic.id), r.user_message, r.reply]);
      qc.invalidateQueries({ queryKey: ["assistant", "conversations"] });
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== optimistic.id));
      setInput(q);
      toast.error(e instanceof ApiError ? e.message : "The assistant couldn't answer right now.");
    } finally {
      setSending(false);
    }
  };

  const remove = async (id: number) => {
    await api.assistant.remove(id).catch(() => undefined);
    if (id === conversationId) { setConversationId(null); setMessages([]); }
    qc.invalidateQueries({ queryKey: ["assistant", "conversations"] });
    setDeleting(null);
    toast.success("Conversation deleted.");
  };

  return (
    <div className="animate-fade-in grid h-[calc(100vh-8.5rem)] min-h-[560px] gap-4 lg:grid-cols-[260px_1fr]">
      <Card className="hidden flex-col overflow-hidden lg:flex">
        <div className="border-b p-3">
          <Button className="w-full" variant="outline" onClick={() => { setConversationId(null); setMessages([]); }}><MessageSquarePlus /> New conversation</Button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 scrollbar-thin">
          <p className="px-2 pb-1 pt-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">History</p>
          {!conversations.length && <p className="px-2 py-4 text-sm text-muted-foreground">No conversations yet.</p>}
          {conversations.map((c) => (
            <div key={c.id} className={cn("group flex items-center gap-1 rounded-lg", c.id === conversationId ? "bg-accent" : "hover:bg-accent/60")}>
              <button className="min-w-0 flex-1 px-2.5 py-2 text-left" onClick={() => open(c.id)}>
                <p className="truncate text-sm">{c.title}</p>
                <p className="text-[11px] text-muted-foreground">{new Date(c.updated_at + "Z").toLocaleDateString("en-US", { month: "short", day: "numeric" })} · {c.message_count} messages</p>
              </button>
              <Button variant="ghost" size="icon-sm" className="mr-1 opacity-0 group-hover:opacity-100 focus:opacity-100" aria-label="Delete conversation" onClick={() => setDeleting(c.id)}><Trash2 /></Button>
            </div>
          ))}
        </div>
      </Card>

      <Card className="flex min-h-0 flex-col overflow-hidden">
        <div className="flex items-center justify-between gap-3 border-b px-5 py-3">
          <div className="flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-navy-900"><Sparkles className="h-4 w-4 text-emerald-300" /></span>
            <div>
              <p className="font-semibold leading-tight">FinPilot AI Assistant</p>
              <p className="text-xs text-muted-foreground">Answers from your own records · runs locally · can't move money</p>
            </div>
          </div>
          <Button variant="outline" size="sm" className="lg:hidden" onClick={() => { setConversationId(null); setMessages([]); }}><MessageSquarePlus /> New</Button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:px-6 scrollbar-thin" aria-live="polite">
          {!messages.length ? (
            <div className="mx-auto max-w-2xl py-6 text-center">
              <span className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-navy-900"><Bot className="h-6 w-6 text-emerald-300" /></span>
              <h2 className="mt-4 text-xl font-semibold tracking-tight">Hi {user?.full_name.split(" ")[0]}, what would you like to know?</h2>
              <p className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">
                Ask about your spending, budgets, accounts, debts or goals — or ask me to explain a financial term. I calculate answers from your FinPilot data and never invent numbers.
              </p>
              <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">
                {(suggestions?.suggestions ?? []).slice(0, 10).map((s) => (
                  <button key={s} onClick={() => send(s)} className="rounded-lg border bg-card px-3 py-2.5 text-sm transition-colors hover:border-primary/40 hover:bg-accent/40">{s}</button>
                ))}
              </div>
            </div>
          ) : messages.map((m) => <Message key={m.id} m={m} onSuggest={send} />)}
          {sending && (
            <div className="flex gap-2.5">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-navy-900"><Sparkles className="h-4 w-4 text-emerald-300" /></span>
              <div className="flex items-center gap-2 rounded-2xl border bg-card px-4 py-2.5 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Checking your records…</div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form className="border-t p-3 sm:p-4" onSubmit={(e) => { e.preventDefault(); send(input); }}>
          <div className="flex items-end gap-2">
            <Textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
              placeholder="Ask about your finances… e.g. How much did I spend on dining last month?"
              rows={1}
              maxLength={500}
              className="max-h-32 min-h-[42px] resize-none"
              aria-label="Message"
            />
            <Button type="submit" size="icon" className="h-[42px] w-[42px] shrink-0" disabled={!input.trim() || sending} aria-label="Send"><Send /></Button>
          </div>
          <p className="mt-2 text-[11px] text-muted-foreground">Information, not financial advice. The assistant can't make payments or transfers — decisions stay with you.</p>
        </form>
      </Card>
      <ConfirmDialog open={deleting !== null} onOpenChange={(o) => !o && setDeleting(null)} title="Delete this conversation?" description="The conversation history will be permanently removed." onConfirm={() => deleting !== null && remove(deleting)} />
    </div>
  );
}
