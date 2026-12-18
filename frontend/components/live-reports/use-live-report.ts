'use client';

import { getErrorMessage, isApiError } from '@/lib/api-error';
import { fetchThreadMessages, FOLLOW_INTERVAL_MS } from '@/lib/chat/follow';
import { streamChatTurn } from '@/lib/chat/stream';
import type { ChatMessage } from '@/lib/chat/turn';
import {
  cancelChatTurnApiChatThreadsThreadIdCancelPost,
  deleteProjectEndpointApiProjectProjectIdDelete,
  getLiveReportCostApiLiveReportsProjectIdCostGet,
  getLiveReportDocumentApiLiveReportsProjectIdDocumentGet,
  listLiveReportFilesApiLiveReportsProjectIdFilesGet,
  openLiveReportConversationApiLiveReportsProjectIdConversationPost,
} from '@/lib/generated-api';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { authorQuestions, FILE_OF, fileContent, MESSAGES, researchItems, type Exchange } from './live-report-state';
import { finishesMapAlone, intakeTime, missingOutputs, stepOf } from './run-step';
import { READ_POLL_MS, startReport, type StartStage } from './start-report';
import { forgetStop, rememberStop, stoppedOn } from './stopped-turns';

export const liveReportKey = (reportId: string | null) => ['live-report', reportId] as const;

/** The conversation a live report's agent talks in, opened (or created) from its project. */
const openConversation = (reportId: string) =>
  openLiveReportConversationApiLiveReportsProjectIdConversationPost({ path: { project_id: reportId } });

/** Stands for the report being started, before its project exists. */
const NEW = 'new';

/** The text of a stored message: a string, or its text blocks joined. */
export function messageText(message: ChatMessage): string {
  const { content } = message;
  if (typeof content === 'string') return content;
  return content.map((block) => ('text' in block && typeof block.text === 'string' ? block.text : '')).join('');
}

/**
 * Why a report can't be shown: it doesn't exist (or isn't a live report), or
 * reading it failed and may work on a retry. Never shown as an empty report.
 */
export function loadFailure(error: Error | null, kind: string | undefined): 'not-found' | 'error' | null {
  if (isApiError(error, 404) || (kind !== undefined && kind !== 'live_report')) return 'not-found';
  return error ? 'error' : null;
}

/** The person's messages and the agent's replies to them, without tool traffic. */
export function conversationOf(messages: ChatMessage[]): Exchange[] {
  return messages.flatMap((message): Exchange[] => {
    const text = messageText(message).trim();
    if (!text) return [];
    if (message.type === 'human') return [{ from: 'you', text }];
    if (message.type === 'ai' && !message.tool_calls?.length) return [{ from: 'agent', text }];
    return [];
  });
}

/**
 * One live report: its files, its hidden conversation, and the actions the
 * buttons take on it. While the agent works the page polls, so files appear as
 * they are written, including each research note.
 */
/** One query's read, as React Query reports it. */
interface Read {
  isFetching: boolean;
  dataUpdatedAt: number;
}

/**
 * Whether ``reads`` (the files and messages) were read after the thread was last
 * looked at, and nothing is reading still. When a turn ends the page reads them again:
 * until then they may predate what the turn wrote last, such as the map's decisions.
 */
export function readSince(thread: Read, ...reads: Read[]): boolean {
  return !thread.isFetching && reads.every((read) => !read.isFetching && read.dataUpdatedAt >= thread.dataUpdatedAt);
}

/**
 * One live report, by its id: its project's. Its agent talks in a conversation of
 * the project, the latest, opened the first time the report is.
 */
export function useLiveReport(reportId: string | null) {
  const queryClient = useQueryClient();
  // The layout keeps this hook mounted from one report to the next, so a turn's
  // state is kept by the report it belongs to: opening another report mid-turn
  // must not show this one's turn or its error there.
  const [sendingFor, setSendingFor] = useState<ReadonlySet<string>>(new Set());
  const [errors, setErrors] = useState<Readonly<Record<string, string>>>({});
  // Where a new report's start has got to (uploading, reading it), while it starts.
  const [startStage, setStartStage] = useState<StartStage | null>(null);
  // Reports whose turn the person stopped: the page doesn't carry their work on alone.
  const [stoppedFor, setStoppedFor] = useState<ReadonlySet<string>>(new Set());
  // The mapping passes whose checks the page carried on, by report and intake: once each.
  const carriedOn = useRef(new Set<string>());
  const key = reportId ?? NEW;
  const enabled = reportId !== null;

  const setSending = (id: string, on: boolean) =>
    setSendingFor((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  const setError = (id: string, text: string | null) =>
    setErrors((prev) => {
      const next = { ...prev };
      if (text === null) delete next[id];
      else next[id] = text;
      return next;
    });

  const threadKey = [...liveReportKey(reportId), 'thread'] as const;
  const thread = useQuery({
    queryKey: threadKey,
    queryFn: async () => {
      const next = await openConversation(reportId!);
      // As /chat's followThread does: whenever the thread is read idle (the turn just
      // ended, this is the first look, or a reload found it idle), read the files and
      // messages once more, so they are never older than this read: what the page does
      // next on its own (`readSince`) waits for that. A read already in flight may
      // predate the end, so it is cancelled first (refetching alone would reuse it
      // while there's no data yet). An idle thread isn't polled, so this runs only on
      // a look. Never the thread's own key: refetching it from inside its fetch would loop.
      if (!next.is_running) {
        for (const part of ['files', 'messages', 'cost']) {
          const key = [...liveReportKey(reportId), part];
          void queryClient.cancelQueries({ queryKey: key }).then(() => queryClient.refetchQueries({ queryKey: key }));
        }
      }
      return next;
    },
    enabled,
    refetchInterval: (query) => (query.state.data?.is_running ? FOLLOW_INTERVAL_MS : false),
  });
  const working = sendingFor.has(key) || Boolean(thread.data?.is_running);
  const poll = working ? FOLLOW_INTERVAL_MS : false;

  // The conversation's own id: its messages are read, its turns streamed and stopped by it.
  const threadId = thread.data?.id ?? null;
  const files = useQuery({
    queryKey: [...liveReportKey(reportId), 'files'],
    queryFn: () => listLiveReportFilesApiLiveReportsProjectIdFilesGet({ path: { project_id: reportId! } }),
    enabled,
    refetchInterval: poll,
  });
  // What the model calls have cost so far, the subagents' included: it grows as the agent works.
  const cost = useQuery({
    queryKey: [...liveReportKey(reportId), 'cost'],
    queryFn: () => getLiveReportCostApiLiveReportsProjectIdCostGet({ path: { project_id: reportId! } }),
    enabled,
    refetchInterval: poll,
  });
  const messages = useQuery({
    queryKey: [...liveReportKey(reportId), 'messages'],
    queryFn: () => fetchThreadMessages(threadId!),
    enabled: threadId !== null,
    refetchInterval: poll,
  });

  const conversation = conversationOf(messages.data ?? []);
  // A start the page didn't finish: the report is in its project and nothing was sent.
  // Asks where its report stands, again while it's being read.
  const stalled = enabled && messages.isSuccess && conversation.length === 0 && !working;
  const document = useQuery({
    queryKey: [...liveReportKey(reportId), 'document'],
    queryFn: () => getLiveReportDocumentApiLiveReportsProjectIdDocumentGet({ path: { project_id: reportId! } }),
    enabled: enabled && stalled,
    refetchInterval: (query) => (query.state.data?.state === 'reading' ? READ_POLL_MS : false),
  });
  const sent = conversation.filter((m) => m.from === 'you').map((m) => m.text);
  const lastReply = conversation.at(-1)?.from === 'agent' ? conversation.at(-1)?.text : undefined;
  const fileList = files.data ?? [];
  const research = researchItems(fileContent(fileList, FILE_OF.plan), fileList, fileContent(fileList, FILE_OF.map));
  const step = stepOf(fileList, sent);

  const refresh = () => queryClient.invalidateQueries({ queryKey: liveReportKey(reportId) });

  /** Send one message into a live report's conversation and wait for the turn to end. */
  async function send(message: string, id = reportId) {
    if (!id) return;
    setSending(id, true);
    setError(id, null);
    setStoppedFor((prev) => new Set([...prev].filter((stopped) => stopped !== id)));
    forgetStop(id);
    try {
      const conversation = id === reportId && thread.data ? thread.data : await openConversation(id);
      for await (const event of streamChatTurn({ threadId: conversation.id, message })) {
        if (event.t === 'error') setError(id, event.v);
        // Files land in the thread's state as the agent writes them.
        if (event.t === 'tool_result') queryClient.invalidateQueries({ queryKey: [...liveReportKey(id), 'files'] });
      }
    } catch (caught) {
      setError(id, getErrorMessage(caught, 'The agent could not take that message.'));
    } finally {
      // Working until the turn's files and messages are read again: what the page does
      // next, such as carrying the map's checks on, must see what the turn wrote last.
      await queryClient.invalidateQueries({ queryKey: liveReportKey(id) });
      setSending(id, false);
    }
  }

  const loading = enabled && (thread.isPending || files.isPending || messages.isPending);
  // A turn that ended before the map's checks finished (its worker restarted, say) is
  // carried on as soon as the page sees it: the turn lives on the server, outside React.
  // Only on files and messages read since the turn was seen to end, or a turn that did
  // finish the checks would look as if it hadn't.
  const finishMap =
    !loading &&
    readSince(thread, files, messages) &&
    finishesMapAlone(fileList, {
      step,
      working,
      lastSent: sent.at(-1),
      stopped: stoppedFor.has(key) || (reportId !== null && stoppedOn(reportId, intakeTime(fileList))),
    });
  const pass = `${reportId}:${intakeTime(fileList)}`;
  useEffect(() => {
    if (!finishMap || carriedOn.current.has(pass)) return;
    carriedOn.current.add(pass);
    void send(MESSAGES.finishMapChecks);
    // `send` is a new function each render; the pass decides whether to send.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finishMap, pass]);

  return {
    loading,
    // A stalled start whose report can't be looked up offers a retry, not an endless wait.
    failed: loadFailure(
      thread.error ?? files.error ?? messages.error ?? (stalled ? document.error : null),
      thread.data?.kind,
    ),
    /** The report's file name, as the thread was titled when it started. */
    title: thread.data?.title ?? null,
    working,
    /** What a new report's start is doing, for the upload box; null once it's sent. */
    starting: reportId === null ? (startStage?.label ?? null) : null,
    /** Where a stalled start's report stands in its project; null unless the start stalled. */
    readState: stalled ? (document.data?.state ?? null) : null,
    /** The live report's project, which it is: its document, files and images. */
    projectId: reportId,
    error: errors[key] ?? null,
    files: fileList,
    /** The stored messages, tool calls included, for the conversation panel. */
    messages: messages.data ?? [],
    conversation,
    /** The last message the person (a button) sent. */
    lastSent: sent.at(-1),
    lastReply,
    /** What the report's model calls have cost so far; null before the first. */
    cost: cost.data ?? null,
    /** The plan's researched items, each with its note's verdict once written. */
    research,
    researchDone: research.length > 0 && research.every((item) => item.verdict),
    /** Outputs asked for on the brief and not written; none while the agent works. */
    missing: working ? [] : missingOutputs(fileList, conversation),
    /** The questions for the authors the current step asks: the intake's, then the brief's. */
    questions: authorQuestions(fileContent(fileList, step === 'intake' ? FILE_OF.intake : FILE_OF.brief)),
    step,
    send: (message: string) => send(message),
    refresh,
    async stop() {
      if (!reportId || !threadId) return;
      setStoppedFor((prev) => new Set(prev).add(reportId));
      rememberStop(reportId, intakeTime(fileList));
      try {
        await cancelChatTurnApiChatThreadsThreadIdCancelPost({ path: { thread_id: threadId } });
      } catch (caught) {
        setError(reportId, getErrorMessage(caught, 'The agent may still be working: stopping it failed. Try again.'));
      }
      await refresh();
    },
    /** Delete this live report: its project, with its files and conversations. Whether it did. */
    async remove(): Promise<boolean> {
      if (!reportId) return false;
      try {
        await deleteProjectEndpointApiProjectProjectIdDelete({ path: { project_id: reportId } });
        return true;
      } catch (caught) {
        setError(reportId, getErrorMessage(caught, "The live report couldn't be deleted. Try again."));
        return false;
      }
    },
    /**
     * Start a new live report from a document: create its project, upload the report
     * there and wait until it has been read, then send the first turn, which reads it
     * from the project.
     */
    async start(file: File, onCreated: (id: string) => void) {
      setError(NEW, null);
      setSending(NEW, true);
      try {
        const { id, read } = await startReport(file, setStartStage);
        setSending(NEW, false);
        setStartStage(null);
        onCreated(id);
        // Not read in time: the live report waits for it, and offers Start once it's read.
        if (read) await send(MESSAGES.start, id);
      } catch (caught) {
        setError(NEW, getErrorMessage(caught, `Could not read "${file.name}".`));
        setSending(NEW, false);
        setStartStage(null);
      }
    },
  };
}

export type LiveReport = ReturnType<typeof useLiveReport>;
