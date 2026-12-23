type LatestRequest = {
  begin(): {
    signal: AbortSignal;
    current(): boolean;
  };
  cancel(): void;
};

(function (root: typeof globalThis) {
  function localDate(now: Date = new Date()): string {
    return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
  }

  function latestRequest(): LatestRequest {
    let controller: AbortController | undefined;
    return {
      begin() {
        controller?.abort();
        const current = new AbortController();
        controller = current;
        return {
          signal: current.signal,
          current: () => controller === current && !current.signal.aborted,
        };
      },
      cancel() {
        controller?.abort();
        controller = undefined;
      },
    };
  }

  const api = { localDate, latestRequest };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else (root as typeof globalThis & { PjUtils: typeof api }).PjUtils = api;
})(globalThis);
