/**
 * Bridge between Clipforge (Python) and the official Google Stitch SDK.
 * Usage:
 *   node stitch_bridge.mjs list
 *   node stitch_bridge.mjs generate PROMPT OUTPUT_PATH [PROJECT_ID]
 *
 * Authentication: STITCH_API_KEY environment variable.
 */
import { writeFile, mkdir } from "node:fs/promises";
import { dirname } from "node:path";
import { stitch, StitchError } from "@google/stitch-sdk";

function fail(message) {
  console.error(JSON.stringify({ ok: false, error: message }));
  process.exit(1);
}

async function main() {
  const [command, ...args] = process.argv.slice(2);
  if (!process.env.STITCH_API_KEY) {
    fail("STITCH_API_KEY is not set.");
  }

  if (command === "list") {
    const projects = await stitch.projects();
    console.log(
      JSON.stringify({
        ok: true,
        projects: projects.map((p) => ({ id: p.projectId, name: p.data?.title || p.data?.name || "" })),
      })
    );
    return;
  }

  if (command === "generate") {
    const [prompt, outputPath, projectId] = args;
    if (!prompt || !outputPath) fail("generate requires PROMPT and OUTPUT_PATH.");

    let project;
    if (projectId) {
      project = stitch.project(projectId);
    } else {
      const existing = await stitch.projects();
      project = existing[0] || (await stitch.createProject("Clipforge Thumbnails"));
    }

    let screen;
    try {
      screen = await project.generate(prompt, "MOBILE", "GEMINI_3_FLASH");
    } catch (err) {
      if (err instanceof StitchError && err.code === "CLARIFICATION_REQUIRED") {
        const answer = err.clarification?.suggestions?.[0] || "Keep it simple and bold";
        screen = await project.generate(answer, "MOBILE", "GEMINI_3_FLASH");
      } else {
        throw err;
      }
    }

    const imageUrl = await screen.getImage();
    if (!imageUrl) fail("Stitch did not return a screenshot URL.");

    const response = await fetch(imageUrl);
    if (!response.ok) fail(`Could not download Stitch screenshot (HTTP ${response.status}).`);
    const bytes = Buffer.from(await response.arrayBuffer());
    await mkdir(dirname(outputPath), { recursive: true });
    await writeFile(outputPath, bytes);

    console.log(
      JSON.stringify({
        ok: true,
        project_id: project.projectId,
        screen_id: screen.id || screen.screenId || "",
        image_url: imageUrl,
        output: outputPath,
        bytes: bytes.length,
      })
    );
    return;
  }

  fail(`Unknown command: ${command || "(none)"}`);
}

main().catch((err) => fail(`${err?.name || "Error"}: ${err?.message || String(err)}`));
