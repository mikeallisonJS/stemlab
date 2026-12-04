import { contextBridge, ipcRenderer, webUtils } from "electron";

const argument = (name: string) => {
  const prefix = `--stemlab-${name}=`;
  const found = process.argv.find((arg) => arg.startsWith(prefix));
  return found ? found.slice(prefix.length) : undefined;
};

export interface ShellState {
  phase: "starting" | "bootstrap" | "error" | "ready";
  message: string;
  actions: Array<"bootstrap" | "continue" | "retry" | "quit">;
}

const shell = {
  api: argument("api"),
  version: argument("version"),
  pathForFile: (file: File): string => webUtils.getPathForFile(file),
  storage: {
    getItem: (key: string): string | null => ipcRenderer.sendSync("storage:get", key),
    setItem: (key: string, value: string): void => ipcRenderer.send("storage:set", key, value),
  },
  onLog: (callback: (line: string) => void) => {
    ipcRenderer.on("log", (_event, line: string) => callback(line));
  },
  onState: (callback: (state: ShellState) => void) => {
    ipcRenderer.on("state", (_event, state: ShellState) => callback(state));
  },
  action: (name: ShellState["actions"][number]) => ipcRenderer.send("action", name),
  bootstrap: () => ipcRenderer.send("bootstrap"),
  checkForUpdates: (): Promise<{ state: string; version?: string; message?: string }> =>
    ipcRenderer.invoke("update:check"),
};

export type Shell = typeof shell;

contextBridge.exposeInMainWorld("stemlab", shell);
