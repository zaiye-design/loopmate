export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/backend${path}`, {
      ...options,
      cache: "no-store",
      credentials: "include",
      signal: options.signal ?? AbortSignal.timeout(15000),
      headers: {
        "Content-Type": "application/json",
        "X-LoopMate-Request": "1",
        ...options.headers,
      },
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError(0, "无法连接服务，请检查网络并重试");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((item: { msg: string }) => item.msg).join("；")
          : body.message || `请求失败（${response.status}）`;
    if (response.status === 401 && typeof window !== "undefined")
      window.dispatchEvent(new Event("loopmate:unauthorized"));
    throw new ApiError(response.status, message);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export type Health = { status: "ok" | "error"; service: string };
export async function requestHealth(path: string): Promise<Health> {
  const body = await api<Health>(path);
  if (body.status !== "ok") throw new Error("服务响应异常");
  return body;
}
