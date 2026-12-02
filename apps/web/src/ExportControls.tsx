import { useEffect, useRef, useState } from "react";
import { gpxFile } from "./api";
import { messages } from "./model";

export default function ExportControls({
  identity,
  disabled,
}: {
  identity: string;
  disabled: boolean;
}) {
  const current = useRef({ identity, disabled });
  current.current = { identity, disabled };
  const [shareFile, setShareFile] = useState<File | null>(null);
  const [fetching, setFetching] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    current.current = { identity, disabled };
    const controller = new AbortController();
    setShareFile(null);
    setMessage("");
    if (
      !disabled &&
      typeof navigator.canShare === "function" &&
      typeof navigator.share === "function"
    ) {
      gpxFile(identity, controller.signal)
        .then((file) => {
          if (
            !controller.signal.aborted &&
            navigator.canShare({ files: [file] })
          )
            setShareFile(file);
        })
        .catch(() => {
          /* Normal download remains available. */
        });
    }
    return () => {
      controller.abort();
      current.current = { identity: "", disabled: true };
    };
  }, [identity, disabled]);
  const download = async () => {
    if (disabled) return;
    const requested = identity;
    setFetching(true);
    setMessage("");
    try {
      const file = shareFile ?? (await gpxFile(requested));
      if (current.current.identity !== requested || current.current.disabled)
        return;
      const url = URL.createObjectURL(file),
        link = document.createElement("a");
      link.href = url;
      link.download = file.name;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 10000);
      setMessage(messages.download);
    } catch (error) {
      if (current.current.identity === requested)
        setMessage(
          error instanceof Error ? error.message : "下载失败，请重试。",
        );
    } finally {
      setFetching(false);
    }
  };
  return (
    <section className="export-section">
      <div className="section-heading">
        <h3>准备出发</h3>
        <span>最后一步 · 带走路线</span>
      </div>
      <div className="export-buttons">
        <button
          className="primary export-button"
          disabled={disabled || fetching}
          onClick={download}
          data-version={identity}
        >
          {fetching ? "准备文件…" : "↓ 导出 GPX 1.1"}
        </button>
        {shareFile && !disabled && (
          <button
            className="secondary"
            onClick={async () => {
              if (
                current.current.identity !== identity ||
                current.current.disabled
              )
                return;
              try {
                await navigator.share({ files: [shareFile] });
                setMessage(messages.share);
              } catch (error) {
                setMessage(
                  error instanceof DOMException && error.name === "AbortError"
                    ? "分享已取消，可继续下载文件。"
                    : "分享不可用，请下载后手动导入。",
                );
              }
            }}
          >
            分享 GPX
          </button>
        )}
      </div>
      <p className="fineprint" role="status">
        {message || "下载文件后，通过 iGPSPORT App 手动导入。"}
      </p>
    </section>
  );
}
