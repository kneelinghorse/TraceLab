/**
 * One id per tool call.
 *
 * A tool call can ask the API for several things. Every request it makes carries the
 * same id in `X-TraceLab-Tool-Call`, so the API can count the tool call once however
 * many requests it took. The id is random, made when the tool call starts, and says
 * nothing about the machine, the agent or the arguments.
 */
import { AsyncLocalStorage } from 'node:async_hooks';
import { randomUUID } from 'node:crypto';

export const TOOL_CALL_HEADER = 'X-TraceLab-Tool-Call';

const running = new AsyncLocalStorage<string>();

/** Runs `work` as one tool call. Tool calls that run at the same time keep their own ids. */
export function asToolCall<T>(work: () => Promise<T>): Promise<T> {
  return running.run(randomUUID(), work);
}

/** The id of the tool call this code is running inside, or undefined outside any. */
export function currentToolCall(): string | undefined {
  return running.getStore();
}
