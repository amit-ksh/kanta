"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Document, Page, pdfjs } from "react-pdf";
import { Button } from "@/components/ui/button";
import { DataProblem, DataSkeleton } from "./QueryState";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

export default function PdfEvidence({ url, initialPage, overlay }: {
  url: string;
  initialPage: number;
  overlay: (page: number, size?: { width: number; height: number }) => ReactNode;
}) {
  const t = useTranslations("audit");
  const host = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(initialPage);
  const [attempt, setAttempt] = useState(0);
  const [naturalSize, setNaturalSize] = useState<{ page: number; width: number; height: number }>();
  const current = count ? Math.min(page, count) : page;

  useEffect(() => {
    const node = host.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const retry = <DataProblem message={t("fileError")} retry={() => setAttempt((n) => n + 1)} />;
  return (
    <div ref={host} className="min-w-0">
      <Document key={attempt} file={url} suspense={false} loading={<DataSkeleton rows={3} />} error={retry}
        onLoadSuccess={({ numPages }) => setCount(numPages)}>
        {count > 0 && width > 0 && (
          <>
            <div className="relative w-fit max-w-full">
              <Page pageNumber={current} width={width} renderTextLayer={false} renderAnnotationLayer={false}
                loading={<DataSkeleton rows={3} />} error={retry} onLoadSuccess={(loaded) => {
                  const { width, height } = loaded.getViewport({ scale: 1 });
                  setNaturalSize({ page: current, width, height });
                }} />
              {naturalSize?.page === current && overlay(current, naturalSize)}
            </div>
            {count > 1 && <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button variant="outline" size="xs" disabled={current <= 1} onClick={() => setPage(current - 1)}>
                {t("previousPage")}
              </Button>
              <span className="meta-label">{t("pageCount", { page: current, count })}</span>
              <Button variant="outline" size="xs" disabled={current >= count} onClick={() => setPage(current + 1)}>
                {t("nextPage")}
              </Button>
            </div>}
          </>
        )}
      </Document>
    </div>
  );
}
