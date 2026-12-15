import { useEffect, useState } from "react";
import { useBeforeUnload, useBlocker } from "react-router";
import type { Model } from "../types";

type EditTarget = Model | "new";
type Phase = "clean" | "dirty" | "saving";

export function useModelEditing() {
  const [editing, setEditing] = useState<EditTarget | null>(null);
  const [phase, setPhase] = useState<Phase>("clean");
  const [pending, setPending] = useState<{ action: () => void } | null>(null);
  const dirty = phase !== "clean";
  const saving = phase === "saving";
  const navigation = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useBeforeUnload((event) => {
    if (dirty) event.preventDefault();
  });

  // A navigation requested while saving no longer needs confirmation after success.
  useEffect(() => {
    if (!dirty && navigation.state === "blocked") navigation.proceed();
  }, [dirty, navigation]);

  function close() {
    setEditing(null);
    setPhase("clean");
    setPending(null);
  }

  function guard(action: () => void = () => {}) {
    if (saving) return;
    if (dirty) {
      setPending({ action });
      return;
    }
    close();
    action();
  }

  return {
    editing,
    dirty,
    saving,
    guard,
    close,
    openEditor: (target: EditTarget | null) => setEditing(target),
    markDirty: () => setPhase("dirty"),
    setSaving: (busy: boolean) => setPhase(busy ? "saving" : "dirty"),
    confirmingDiscard: !!pending || (dirty && !saving && navigation.state === "blocked"),
    cancelDiscard() {
      setPending(null);
      navigation.reset?.();
    },
    confirmDiscard() {
      if (navigation.state === "blocked") navigation.proceed();
      else {
        close();
        pending?.action();
      }
    },
  };
}
