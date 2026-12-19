import { ArrowLeft, ExternalLink, Layers3, RefreshCw, Save, Send, Upload } from "lucide-react";
import { Panel, Toggle } from "../../components/StudioPrimitives.jsx";
import { ui } from "../../ui.js";
import { recommendedModel } from "./options.js";

function ComfyUIPanel({ comfyui, draft, onChange, onSaveComfyUI }) {
  const chosen = comfyui.prompt_inputs.findIndex((row) =>
    row.node === comfyui.prompt_node && row.input === comfyui.prompt_input);
  const url = draft.comfyui?.url ?? comfyui.url;
  const outputDir = draft.comfyui?.output_dir ?? comfyui.output_dir;
  const blurOnEnter = (event) => { if (event.key === "Enter") { event.preventDefault(); event.currentTarget.blur(); } };
  async function loadWorkflow(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) onSaveComfyUI({ workflow: await file.text(), workflow_name: file.name });
  }
  return (
    <Panel icon={Send} title="ComfyUI" subtitle="Send finished prompts to your own ComfyUI">
      <label className={ui.field}>
        <span>ComfyUI address</span>
        {/* Saved on leaving the field, like the other ComfyUI choices. */}
        <input className={ui.input} value={url} placeholder="http://127.0.0.1:8188"
          onChange={(event) => onChange("comfyui", { ...draft.comfyui, url: event.target.value })}
          onKeyDown={blurOnEnter}
          onBlur={() => { if (url.trim() !== comfyui.url) onSaveComfyUI({ url: url.trim() }); }} />
      </label>
      <label className={`${ui.field} mt-4`}>
        <span>ComfyUI output folder</span>
        <input className={ui.input} value={outputDir} placeholder="Found automatically from ComfyUI"
          onChange={(event) => onChange("comfyui", { ...draft.comfyui, output_dir: event.target.value })}
          onKeyDown={blurOnEnter}
          onBlur={() => { if (outputDir.trim() !== comfyui.output_dir) onSaveComfyUI({ output_dir: outputDir.trim() }); }} />
        <small className={ui.directorDescription}>
          Every image is saved in its goated-prompter folder with a .txt of its prompt. Leave empty to use the folder
          ComfyUI reports.</small>
      </label>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <label className={ui.button}>
          <Upload size={14} />{comfyui.workflow_name ? "Replace workflow" : "Load workflow"}
          <input type="file" accept=".json,application/json" className="sr-only" onChange={loadWorkflow} />
        </label>
        <span className="text-[13px] text-muted wrap-anywhere">{comfyui.workflow_name || "No workflow loaded"}</span>
      </div>
      {comfyui.workflow_name && (
        <label className={`${ui.field} mt-4`}>
          <span>Input that receives the prompts</span>
          <select className={ui.select} value={chosen < 0 ? "" : chosen}
            onChange={(event) => {
              const row = comfyui.prompt_inputs[Number(event.target.value)];
              if (row) onSaveComfyUI({ prompt_node: row.node, prompt_input: row.input });
            }}>
            {chosen < 0 && <option value="">Choose an input…</option>}
            {comfyui.prompt_inputs.map((row, index) => <option key={index} value={index}>{row.label}</option>)}
          </select>
        </label>
      )}
      {comfyui.workflow_name && chosen < 0 && <p className={ui.warningNote}>
        This workflow has no prompt-list input. Choose the input that receives the prompts.
      </p>}
      <p className={ui.subtleNote}>
        In ComfyUI, open your workflow and use Workflow &gt; Export (API), then load that file here.
        Each prompt goes on its own line of the chosen input, such as a CR Prompt List&apos;s
        multiline_text, so all prompts render in one job. Sending unloads the prompt engine first and
        asks ComfyUI to free its memory when the job ends. ComfyUI itself is never started or stopped.
      </p>
    </Panel>
  );
}

export default function SettingsTab({ backend, models, draft, onChange, profiles,
  configuredBackend, busy, saving, actionBusy, onSave, onModelAction, onBack, comfyui, onSaveComfyUI }) {
  return (
    <>
      <div className={ui.pageHeading}>
        <div><h2>Settings</h2><p>Connect your local models and choose how they run.</p></div>
        <button className={ui.button} onClick={onBack}>
          <ArrowLeft size={16} />Back to builder
        </button>
      </div>
      <form onSubmit={onSave} className={ui.settingsForm}>
        <fieldset disabled={busy || saving || actionBusy}>
          <Panel icon={Layers3} title="Local models" subtitle={`Configured backend: ${backend}`}>
            <label className={ui.field}>
              <span>Models directory</span>
              <input className={ui.input} required value={draft.models_directory || ""}
                aria-describedby="folder-help"
                onChange={(event) => onChange("models_directory", event.target.value)} />
            </label>
            <p className={ui.subtleNote} id="folder-help">
              Enter an existing folder path on the server. This folder
              is scanned directly and recursively; no LLM folder is
              appended. Put each model GGUF in its own subfolder, with its
              matching mmproj GGUF beside it for image input. A folder
              containing the files directly also works. Models without an
              mmproj appear as text-only engines; reference images are
              disabled while one is selected.
            </p>
            <div className={`${ui.subtleNote} flex flex-wrap items-center gap-x-3 gap-y-2`}>
              <span><b>Recommended model: {recommendedModel.name}.</b> All prompt testing was done with this model;
                others may run, but their results are not guaranteed. Download {recommendedModel.files}.</span>
              <a className={ui.button} href={recommendedModel.url} target="_blank" rel="noopener noreferrer">
                <ExternalLink size={14} />Open on Hugging Face
              </a>
            </div>
            <Toggle label="Keep model loaded"
              description="Retain the model between generations for faster reuse."
              checked={draft.keep_model_loaded}
              onChange={(value) => onChange("keep_model_loaded", value)} />
            <div className="mt-[22px] flex flex-wrap items-center gap-2">
              <button className={ui.primaryButton} type="submit">
                <Save size={14} />{saving ? "Saving..." : "Save settings"}
              </button>
              <button className={ui.button} type="button" onClick={() => onModelAction()}>
                <RefreshCw size={14} />Refresh models
              </button>
              <button className={ui.button} type="button" onClick={() => onModelAction(true)}>
                <Layers3 size={14} />Unload model
              </button>
            </div>
            {busy && <p className={ui.warningNote}>
              Settings are read-only while a generation job is active.
              Return to the builder to manage the job.
            </p>}
            <p className={`${ui.subtleNote} wrap-anywhere`}>Scanned folder: {models.root}</p>
            <p className={ui.subtleNote}>
              {profiles.length} ready prompt engines found.
              {configuredBackend && " Generation uses your configured backend, even without local models."}
            </p>
            {models.profiles.filter((item) => !item.ready).map((item) => (
              <p className={ui.warningNote} key={item.id}>
                {item.label}: incomplete model. Add the model GGUF to
                this folder, then refresh models.
              </p>
            ))}
            {models.warnings.map((warning, index) => (
              <p className={ui.warningNote} key={index}>{warning}</p>
            ))}
          </Panel>
          {comfyui && <div className="mt-5">
            <ComfyUIPanel comfyui={comfyui} draft={draft} onChange={onChange} onSaveComfyUI={onSaveComfyUI} />
          </div>}
        </fieldset>
      </form>
    </>
  );
}
