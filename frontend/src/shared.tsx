import { createContext, useContext, useState } from "react";
import { useQuery, QueryClient } from "@tanstack/react-query";
import axios from "axios";
import { toast } from "sonner";
import * as Dialog from "@radix-ui/react-dialog";
import { X, Inbox, ChevronRight, ChevronLeft } from "lucide-react";
import { Button } from "./components/ui/button";
export { Button, toast };
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
export const api = axios.create({
  baseURL: "/api/v1",
  headers: { "X-Sieve": "1" },
  withCredentials: true,
});
let refreshing: Promise<any> | null = null;
api.interceptors.response.use(
  (r) => r,
  async (e) => {
    const c = e.config;
    if (
      e.response?.status === 401 &&
      !c.tried &&
      ![
        "/auth/register",
        "/auth/login",
        "/auth/refresh",
        "/auth/logout",
      ].includes(c.url)
    ) {
      c.tried = true;
      try {
        await (refreshing ??= api
          .post("/auth/refresh")
          .finally(() => (refreshing = null)));
      } catch {
        if (client.getQueryData(["/auth/me"])) {
          client.clear();
          location.assign("/login");
        }
        throw e;
      }
      return api(c);
    }
    throw e;
  },
);
export const error = (e: any) =>
  e.response?.data?.detail?.message ||
  e.response?.data?.detail ||
  e.message ||
  "Request failed";
export function useData(
  path: string,
  enabled = true,
  refetchInterval: number | false = false,
) {
  return useQuery<any>({
    queryKey: [path],
    gcTime: /^\/(dependencies|memories|memory-|retrieval-logs|firewall|chat|ai\/)/.test(path)?0:300000,
    queryFn: async () => (await api.get(path)).data,
    enabled,
    refetchInterval,
  });
}
export async function run(
  task: () => Promise<any>,
  msg = "Changes saved",
  after?: () => void,
) {
  try {
    await task();
    await client.invalidateQueries();
    toast.success(msg);
    after?.();
  } catch (e) {
    toast.error(error(e));
  }
}
export const Context = createContext<any>(null);
export const useApp = () => useContext(Context);
export const bytes = (n: number) =>
  n >= 1048576
    ? (n / 1048576).toFixed(2) + " MB"
    : n >= 1024
      ? (n / 1024).toFixed(1) + " KB"
      : n + " B";
export function date(v: string, time = false) {
  if (!v) return "Never";
  const d = new Date(v),
    fmt: any = client.getQueryData(["/settings"]);
  const f = fmt?.personal.date;
  return (
    (f === "iso"
      ? d.toISOString().slice(0, 10)
      : d.toLocaleDateString(undefined, {
          month: f === "long" ? "long" : "short",
          day: "numeric",
          year: "numeric",
        })) +
    (time
      ? " · " +
        (f === "iso"
          ? d.toISOString().slice(11, 16) + " UTC"
          : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }))
      : "")
  );
}
export function Head({ title, sub = "", children = null as any }) {
  return (
    <div className="between head">
      <div>
        <h1>{title}</h1>
        <p>{sub}</p>
      </div>
      {children}
    </div>
  );
}
export function Busy({ query }: any) {
  return query?.isError ? (
    <div className="card">
      <p role="alert">{error(query.error)}</p>
      <Button onClick={() => query.refetch()}>Retry</Button>
    </div>
  ) : (
    <div className="card animate-pulse h-44" aria-label="Loading" />
  );
}
export function Empty({ children }: any) {
  return (
    <div className="empty">
      <Inbox />
      {children}
    </div>
  );
}
export function Badge({ children }: any) {
  return (
    <span className={"badge " + String(children).split(" ")[0]}>
      {children}
    </span>
  );
}
export function Icon({ label, children, ...props }: any) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={label}
      title={label}
      {...props}
    >
      {children}
    </Button>
  );
}
export function Modal({ title, close, children }: any) {
  return (
    <Dialog.Root open onOpenChange={close}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="modal card" aria-describedby={undefined}>
          <div className="between mb-4">
            <Dialog.Title>{title}</Dialog.Title>
            <Icon label="Close" onClick={close}>
              <X />
            </Icon>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Confirm({ title, detail, action, close }: any) {
  const [busy, set] = useState(false);
  return (
    <Modal title={title} close={close}>
      <p>{detail}</p>
      <div className="row justify-end mt-6">
        <Button variant="outline" onClick={close}>
          Cancel
        </Button>
        <Button
          disabled={busy}
          variant="destructive"
          onClick={async () => {
            set(true);
            await run(action, "Change confirmed", close);
            set(false);
          }}
        >
          Confirm
        </Button>
      </div>
    </Modal>
  );
}
export function Select({ label, values, all, ...props }: any) {
  return (
    <select aria-label={label} {...props}>
      {all && <option value="">{all}</option>}
      {values.map((v: any) => (
        <option key={v.id ?? v} value={v.id ?? v}>
          {v.name ?? v}
        </option>
      ))}
    </select>
  );
}
export function useFilter(initial: any = {}) {
  const [filters, set] = useState<any>({ p: 1, ...initial });
  function update(patch) {
    set({ ...filters, p: 1, ...patch });
  }
  const props = (key: string) => ({
    value: filters[key] ?? "",
    onChange: (e) => update({ [key]: e.target.value }),
  });
  return {
    filters,
    update,
    props,
    query: new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== "") as string[][],
    ).toString(),
  };
}
export function Pager({ total, f }: any) {
  const p = f.filters.p;
  return (
    <div className="between mt-4">
      <p>
        {total} {total === 1 ? "record" : "records"}
      </p>
      <div className="row">
        <Icon
          disabled={p === 1}
          label="Previous page"
          onClick={() => f.update({ p: p - 1 })}
        >
          <ChevronLeft />
        </Icon>
        {p} / {Math.ceil(total / 10) || 1}
        <Icon
          disabled={10 * p >= total}
          label="Next page"
          onClick={() => f.update({ p: p + 1 })}
        >
          <ChevronRight />
        </Icon>
      </div>
    </div>
  );
}
export function Avatar({ user }: any) {
  return (
    <span className="avatar">
      {user.name
        .split(/\s+/)
        .slice(0, 2)
        .map((x) => x[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
