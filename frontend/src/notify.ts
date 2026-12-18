import type { Alert, SmartAlert } from "./api";
import { price } from "./format";

/** Browser (desktop) notifications for new strategy, position and market alerts. Opt-in per browser; the choice is kept in localStorage. */
export const NOTIFY_KEY = "traderz.notify";

export type NotifyState = "unsupported" | "denied" | "off" | "on";

export function notifyState(): NotifyState {
  if (typeof Notification === "undefined") return "unsupported";
  if (Notification.permission === "denied") return "denied";
  return Notification.permission === "granted" && localStorage.getItem(NOTIFY_KEY) === "1" ? "on" : "off";
}

/** Turns notifications on (asking the browser for permission if needed) or off. Returns the new state. */
export async function toggleNotify(): Promise<NotifyState> {
  const state = notifyState();
  if (state === "on") {
    localStorage.removeItem(NOTIFY_KEY);
    return "off";
  }
  if (state !== "off") return state;
  const permission = Notification.permission === "granted" ? "granted" : await Notification.requestPermission();
  if (permission !== "granted") return permission === "denied" ? "denied" : "off";
  localStorage.setItem(NOTIFY_KEY, "1");
  return "on";
}

export function notifyAlert(alert: Alert): boolean {
  if (notifyState() !== "on") return false;
  new Notification(`${alert.symbol}: ${alert.action} signal`, {
    body: `${alert.strategy} at ${price(alert.price)}. ${alert.guidance}`,
    tag: `traderz-alert-${alert.id}`, // one notification per alert, even with several tabs open
  });
  return true;
}

export function notifySmartAlert(alert: SmartAlert): boolean {
  if (notifyState() !== "on") return false;
  new Notification(alert.symbol ? `${alert.symbol}: ${alert.title}` : alert.title, {
    body: alert.body,
    tag: `traderz-smart-${alert.id}`,
  });
  return true;
}
