interface StemlabShell {
  api?: string;
  pathForFile: (file: File) => string;
  storage: Pick<Storage, "getItem" | "setItem">;
  bootstrap: () => void;
  version?: string;
  checkForUpdates: () => Promise<{ state: string; version?: string; message?: string }>;
}

interface Window {
  stemlab?: StemlabShell;
}
