"use client";
import { useEffect, useState, useCallback } from "react";
import { api } from "./api";
export function useResource<T>(path: string) {
  const [state, setState] = useState<{
    path: string;
    data?: T;
    error?: string;
  }>({ path: "" });
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => {
    setState({ path: "" });
    setVersion((v) => v + 1);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setState({ path, data });
      })
      .catch((error) => {
        if (!controller.signal.aborted)
          setState({ path, error: error.message });
      });
    return () => controller.abort();
  }, [path, version]);
  return {
    data: state.path === path ? state.data : undefined,
    error: state.path === path ? state.error : undefined,
    refresh,
  };
}
