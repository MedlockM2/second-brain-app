import type { MediaFile, MediaFilesResponse } from "@media-summarizer/core/types/media";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";

/**
 * The files a user sent with a save, on the web (task-647).
 *
 * The same logic as the mobile app, the system's viewer, which here is the
 * browser's: what it displays (images, PDFs, texts, audio) opens in a new tab;
 * what it does not (DOCX, PPTX, XLSX, and HEIC or TIFF outside Safari) is
 * downloaded under its original name — the link carries it in its
 * Content-Disposition.
 *
 * The links are fetched with the page, so a click opens the tab within the
 * user's gesture, where no popup blocker objects. They expire
 * (`expires_in_seconds`) and are renewed before use once they are about to.
 */

/** A link closer than this to its expiry is renewed rather than used. */
const RENEW_MARGIN_SECONDS = 300;

const IS_SAFARI = typeof navigator !== "undefined" && /^((?!chrome|android|crios|fxios|edg).)*safari/i.test(navigator.userAgent);

/** Whether the browser shows this type itself, rather than downloading it. */
export function opensInBrowser(contentType: string): boolean {
  const type = contentType.split(";")[0].trim().toLowerCase();
  if (type === "image/heic" || type === "image/heif" || type === "image/tiff") return IS_SAFARI;
  if (type === "audio/amr") return false;
  return (
    type === "application/pdf" ||
    type.startsWith("image/") ||
    type.startsWith("text/") ||
    type.startsWith("audio/")
  );
}

export function fetchMediaFiles(mediaId: string): Promise<MediaFilesResponse> {
  return apiRequest<MediaFilesResponse>(`/api/media/${encodeURIComponent(mediaId)}/file`);
}

interface Links {
  files: MediaFile[];
  renewAt: number;
}

/**
 * The links of a save's files: `current()` without waiting when they are still
 * good, `fresh()` renewing them first when they are about to expire.
 */
export function useMediaFiles(mediaId: string, enabled: boolean) {
  const [links, setLinks] = useState<Links | null>(null);
  const [failed, setFailed] = useState(false);
  const linksRef = useRef<Links | null>(null);

  const adopt = useCallback((response: MediaFilesResponse): Links => {
    const next = {
      files: response.files,
      renewAt: Date.now() + Math.max(0, response.expires_in_seconds - RENEW_MARGIN_SECONDS) * 1000,
    };
    linksRef.current = next;
    setLinks(next);
    setFailed(false);
    return next;
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    fetchMediaFiles(mediaId).then(
      (response) => {
        if (!cancelled) adopt(response);
      },
      () => {
        if (!cancelled) setFailed(true);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [mediaId, enabled, adopt]);

  /** The links when they can be used right now, `null` when they must be renewed first. */
  const current = useCallback((): MediaFile[] | null => {
    const value = linksRef.current;
    return value && Date.now() < value.renewAt ? value.files : null;
  }, []);

  const fresh = useCallback(async (): Promise<MediaFile[] | null> => {
    const ready = current();
    if (ready) return ready;
    try {
      return adopt(await fetchMediaFiles(mediaId)).files;
    } catch {
      return null;
    }
  }, [adopt, current, mediaId]);

  return { files: links?.files ?? null, failed, current, fresh };
}

/** Navigate to a link whose type the browser downloads: the page stays where it is. */
function download(file: MediaFile) {
  const anchor = document.createElement("a");
  anchor.href = file.url;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}

/**
 * Opens the first file of a save: a new tab, or a download. Returns false when
 * it could not, for the page to say so without a technical cause.
 */
export async function openFirstFile(files: ReturnType<typeof useMediaFiles>): Promise<boolean> {
  const ready = files.current();
  if (ready) {
    const file = ready[0];
    if (!file) return false;
    if (opensInBrowser(file.content_type)) window.open(file.url, "_blank", "noopener,noreferrer");
    else download(file);
    return true;
  }
  // The links have to be renewed first, which leaves the user's gesture: the tab
  // is opened now, empty, and pointed at the file once its link is back.
  const tab = window.open("", "_blank");
  const renewed = await files.fresh();
  const file = renewed?.[0];
  if (!file) {
    tab?.close();
    return false;
  }
  if (opensInBrowser(file.content_type) && tab) {
    tab.opener = null;
    tab.location.href = file.url;
  } else {
    tab?.close();
    download(file);
  }
  return true;
}
