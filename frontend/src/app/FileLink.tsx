import type { ReactNode } from "react";
import { ApiError } from "@/api/client";
import { answerFor, SNAPSHOT } from "@/api/snapshot";
import { Button, LinkButton, toast } from "@/ui";

/** Save an answer that is a file. The public site saved the usual ones, and its engine makes the others. */
async function save(url: string): Promise<void> {
  const reply = await answerFor("GET", url);
  if (!reply.ok) throw new ApiError(((await reply.json().catch(() => null)) as { error?: string } | null)?.error ?? "The file could not be made.", reply.status);
  const name = /filename="([^"]+)"/.exec(reply.headers.get("content-disposition") ?? "")?.[1] ?? "barrel", address = URL.createObjectURL(await reply.blob());
  Object.assign(document.createElement("a"), { href: address, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(address), 10_000);
}

/** A button for a file that the server makes, such as a CSV file with ten years of a balance. `url` comes from `buildUrl`. */
export function FileLink({ url, tip, quiet, small, children }: { url: string; tip?: string; quiet?: boolean; small?: boolean; children: ReactNode }) {
  if (!SNAPSHOT) return <LinkButton quiet={quiet} small={small} icon="download" download data-tip={tip} href={url}>{children}</LinkButton>;
  return <Button quiet={quiet} small={small} icon="download" data-tip={tip} onClick={() => void save(url).catch((e: Error) => toast(`The file was not saved. ${e.message}`, { bad: true }))}>{children}</Button>;
}
