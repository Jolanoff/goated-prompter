import importlib
import json
from dataclasses import replace
from pathlib import Path
import subprocess
import threading
import sys
from types import ModuleType
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.error import URLError
from tests.support.paths import ROOT


# Import backend modules with isolated test state.
PACKAGE = "_goated_backend_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT / "goated_prompter")]
sys.modules[PACKAGE] = package
backends = ModuleType(f"{PACKAGE}.backends")
backends.__path__ = [str(Path(package.__path__[0]) / "backends")]
sys.modules[backends.__name__] = backends
llama = importlib.import_module(f"{PACKAGE}.backends.llama_cpp_process")
openai = importlib.import_module(f"{PACKAGE}.backends.openai_compatible")
contracts = importlib.import_module(f"{PACKAGE}.contracts")


class ProcessManagerTests(unittest.TestCase):
    def setUp(self):
        self.config = llama.LlamaCppLaunchConfig(
            executable=Path("llama-server"), model_path=Path("model.gguf"),
            mmproj_path=Path("mmproj.gguf"), host="127.0.0.1", port=8189,
            context_size=8192, image_min_tokens=1024, gpu_layers="auto",
            reasoning="off", keep_model_loaded=True, max_tokens=768,
            timeout=180, startup_timeout=180, temperature=0.3,
            alias="test", requested_model="Display label",
        )
        self.manager = llama.LlamaCppProcessManager()
        self.process = Mock()
        self.process.poll.return_value = None
        self.process.wait.side_effect = lambda **kwargs: setattr(self.process.poll, "return_value", 0)
        for name, kwargs in (
            ("_runtime_config", {"side_effect": lambda config: config}),
            ("_start_process", {"return_value": self.process}),
            ("_wait_until_ready", {}),
        ):
            patcher = patch.object(self.manager, name, **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(llama, "_log")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_projector_stays_on_the_gpu_unless_the_setting_moves_it(self):
        self.assertNotIn("--no-mmproj-offload", self.config.command())
        moved = replace(self.config, mmproj_on_cpu=True)
        self.assertIn("--no-mmproj-offload", moved.command())
        self.assertNotEqual(moved.compatibility_key, self.config.compatibility_key)
        self.assertNotIn("--no-mmproj-offload", replace(moved, mmproj_path=None).command())

    def test_latest_acquire_retention_wins_in_both_directions(self):
        for first, latest in ((True, False), (False, True)):
            with self.subTest(first=first):
                self.manager._owned = None
                self.process.reset_mock()
                self.process.poll.return_value = None
                owned = self.manager.acquire(replace(self.config, keep_model_loaded=first))
                reused = self.manager.acquire(replace(self.config, keep_model_loaded=latest))
                self.assertIs(reused, owned)
                self.assertEqual(owned.keep_model_loaded, latest)
                self.manager.release(owned)
                self.process.terminate.assert_not_called()
                self.manager.release(reused)
                self.assertEqual(self.manager.owned_process_count, int(latest))
                self.assertEqual(self.process.terminate.call_count, int(not latest))

    def test_idle_retained_server_uses_new_retention(self):
        owned = self.manager.acquire(self.config)
        self.manager.release(owned)
        self.assertIs(self.manager.acquire(replace(self.config, keep_model_loaded=False)), owned)
        self.manager.release(owned)
        self.assertEqual(self.manager.owned_process_count, 0)

    def test_retained_release_keeps_the_server_for_the_next_operation(self):
        config = replace(self.config, keep_model_loaded=False)
        owned = self.manager.acquire(config)
        self.manager.release(owned, retain=True)
        self.process.terminate.assert_not_called()
        self.assertIs(self.manager.acquire(config), owned, "the next operation reuses the loaded model")
        self.manager.release(owned)
        self.assertEqual(self.manager.owned_process_count, 0, "the next release applies the saved setting")

    def test_pending_unload_overrides_a_retained_release(self):
        owned = self.manager.acquire(replace(self.config, keep_model_loaded=False))
        self.assertEqual(self.manager.request_unload(), "pending")
        self.manager.release(owned, retain=True)
        self.assertEqual(self.manager.owned_process_count, 0)

    def test_pending_unload_overrides_latest_retention(self):
        owned = self.manager.acquire(self.config)
        self.assertEqual(self.manager.request_unload(), "pending")
        self.manager.acquire(replace(self.config, keep_model_loaded=True))
        self.manager.release(owned)
        self.process.terminate.assert_not_called()
        self.manager.release(owned)
        self.assertEqual(self.manager.owned_process_count, 0)

    def test_interrupt_active_stops_the_owned_server(self):
        self.manager.acquire(self.config)
        self.assertEqual(self.manager.interrupt_active(), "stopped")
        self.process.terminate.assert_called_once()
        self.assertIsNone(self.manager._owned)

    def test_startup_interrupt_does_not_wait_for_readiness_or_return_a_dead_server(self):
        entered, release, interrupted = threading.Event(), threading.Event(), threading.Event()
        acquired, errors = [], []

        def wait_ready(owned):
            entered.set()
            if not release.wait(4):
                raise RuntimeError("Test readiness barrier timed out")

        def acquire():
            try:
                acquired.append(self.manager.acquire(self.config))
            except Exception as exc:
                errors.append(exc)

        def interrupt():
            self.manager.interrupt_active()
            interrupted.set()

        self.manager._wait_until_ready.side_effect = wait_ready
        worker = threading.Thread(target=acquire, daemon=True)
        canceller = threading.Thread(target=interrupt, daemon=True)
        worker.start()
        try:
            self.assertTrue(entered.wait(2))
            canceller.start()
            self.assertTrue(interrupted.wait(1), "Cancellation waited for the startup readiness barrier")
        finally:
            release.set()
            worker.join(2)
            if canceller.ident is not None:
                canceller.join(2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(canceller.is_alive())
        self.assertEqual(acquired, [])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], llama.BackendGenerationError)
        self.process.terminate.assert_called_once()
        self.assertEqual(self.manager.owned_process_count, 0)

    def test_display_label_does_not_restart(self):
        renamed = replace(self.config, requested_model="Another label")
        self.assertEqual(self.config.command(), renamed.command())
        self.assertEqual(self.config.key, renamed.key)
        self.assertEqual(self.config.compatibility_key, renamed.compatibility_key)
        self.assertFalse(self.manager._model_changed(self.config, renamed))
        owned = self.manager.acquire(self.config)
        self.assertIs(self.manager.acquire(renamed), owned)
        self.manager._start_process.assert_called_once()
        self.process.terminate.assert_not_called()

    def test_launch_uses_one_slot_without_changing_context_or_offload_choice(self):
        for context, layers in ((32768, "auto"), (16384, "all"), (8192, "0")):
            with self.subTest(context=context, layers=layers):
                command = replace(self.config, context_size=context, gpu_layers=layers).command()
                self.assertEqual(command.count("--parallel"), 1)
                self.assertEqual(command[command.index("--parallel") + 1], "1")
                self.assertEqual(command[command.index("--ctx-size") + 1], str(context))
                self.assertEqual(command[command.index("--n-gpu-layers") + 1], layers)

    def test_cli_changes_still_require_restart(self):
        owned = self.manager.acquire(self.config)
        for name, value in (("alias", "other"), ("model_path", Path("other.gguf")),
                            ("context_size", 4096), ("port", 8190)):
            with self.subTest(name=name):
                changed = replace(self.config, **{name: value})
                self.assertNotEqual(self.config.key, changed.key)
                self.assertFalse(self.manager._compatible(owned, changed))

    def test_failed_termination_retains_ownership_at_each_call_site(self):
        for operation in ("release", "unload", "cleanup", "restart", "startup"):
            for failure in ("terminate", "kill", "post_kill_timeout"):
                with self.subTest(operation=operation, failure=failure):
                    self.manager._owned = None
                    self.process.poll.return_value = None
                    self.process.terminate.side_effect = OSError("denied") if failure == "terminate" else None
                    self.process.kill.side_effect = OSError("denied") if failure == "kill" else None
                    self.process.wait.side_effect = subprocess.TimeoutExpired("llama-server", 5)
                    self.manager._wait_until_ready.side_effect = None
                    owned = self.manager.acquire(self.config)
                    self.manager._start_process.reset_mock()
                    if operation == "release":
                        owned.keep_model_loaded = False
                        action = lambda: self.manager.release(owned)
                    elif operation == "startup":
                        self.manager._owned = None
                        self.manager._wait_until_ready.side_effect = llama.BackendGenerationError("not ready")
                        action = lambda: self.manager.acquire(self.config)
                    else:
                        owned.references = 0
                        action = {
                            "unload": self.manager.request_unload,
                            "cleanup": self.manager.cleanup_all,
                            "restart": lambda: self.manager.acquire(replace(self.config, alias="other")),
                        }[operation]
                    with self.assertRaisesRegex(llama.BackendGenerationError, "Could not stop"):
                        action()
                    retained = self.manager._owned
                    self.assertIs(retained.process, self.process)
                    self.assertEqual(retained.references, 0)
                    self.assertTrue(retained.pending_unload)
                    self.assertEqual(self.manager.owned_process_count, 1)
                    if operation != "startup":
                        self.assertIs(retained, owned)
                        self.manager._start_process.assert_not_called()
                    self.process.terminate.side_effect = None
                    self.process.wait.side_effect = lambda **kwargs: setattr(self.process.poll, "return_value", 0)
                    self.assertEqual(self.manager.request_unload(), "unloaded")
                    self.assertIsNone(self.manager._owned)

    def test_kill_escalation_and_exit_race(self):
        for exit_race in (False, True):
            with self.subTest(exit_race=exit_race):
                self.manager._owned = None
                self.process.reset_mock()
                self.process.poll.return_value = None
                owned = self.manager.acquire(replace(self.config, keep_model_loaded=False))
                if exit_race:
                    def terminate():
                        self.process.poll.return_value = 0
                        raise OSError("already exited")
                    self.process.terminate.side_effect = terminate
                else:
                    self.process.wait.side_effect = subprocess.TimeoutExpired("llama-server", 5)
                    self.process.kill.side_effect = lambda: setattr(self.process.poll, "return_value", 0)
                self.manager.release(owned)
                self.assertIsNone(self.manager._owned)
                if not exit_race:
                    self.process.kill.assert_called_once()


class OpenAITimeoutTests(unittest.TestCase):
    def test_repetition_penalty_is_request_local_and_only_sent_to_owned_llama_cpp(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"result"},"finish_reason":"stop"}]}'
        for local, penalty in ((True, 1.1), (True, None), (False, 1.1)):
            with self.subTest(local=local, penalty=penalty):
                backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1",
                    "model": "test", "_is_llama_cpp": local})
                instruction = SimpleNamespace(repeat_penalty=penalty, temperature=None, top_p=None,
                    to_messages=lambda: [{"role": "user", "content": "A clothed boxer holds training pads."}])
                with patch.object(openai, "urlopen", return_value=response) as send, \
                        patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
                        patch.object(openai, "_log_multimodal_messages"):
                    backend.generate(instruction)
                payload = json.loads(send.call_args.args[0].data)
                if local and penalty is not None:
                    self.assertEqual(payload["repeat_penalty"], 1.1)
                else:
                    self.assertNotIn("repeat_penalty", payload)

    def test_invalid_local_repetition_penalty_fails_before_http(self):
        backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1",
            "model": "test", "_is_llama_cpp": True})
        for penalty in (True, "1.1", float("nan"), float("inf"), -1, 2.1):
            with self.subTest(penalty=penalty), patch.object(openai, "urlopen") as send:
                instruction = SimpleNamespace(repeat_penalty=penalty, temperature=None, top_p=None,
                    to_messages=lambda: [{"role": "user", "content": "A clothed boxer holds training pads."}])
                with self.assertRaisesRegex(openai.BackendConfigurationError, "repeat_penalty"):
                    backend.generate(instruction)
                send.assert_not_called()

    def test_timeout_is_passed_to_http_without_shortening_slow_requests(self):
        for requested, expected in ((None, 90), (600, 600), (1800, 1800),
                                    (3600, 3600), (7200, 3600), (0, 1)):
            with self.subTest(timeout=requested):
                settings = {"base_url": "http://127.0.0.1:8189/v1", "model": "test"}
                if requested is not None:
                    settings["timeout"] = requested
                backend = openai.OpenAICompatibleBackend(settings)
                instruction = Mock(image=None, image_2=None, temperature=None, top_p=None)
                instruction.to_messages.return_value = [{"role": "user", "content": "test"}]
                response = MagicMock()
                response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"result"},"finish_reason":"stop"}]}'
                with patch.object(openai, "urlopen", return_value=response) as request, \
                     patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
                     patch.object(openai, "_log_multimodal_messages"):
                    self.assertEqual(backend.generate(instruction), "result")
                self.assertEqual(request.call_args.kwargs["timeout"], expected)

    def test_a_request_seed_is_sent_to_the_engine(self):
        backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1", "model": "test"})
        for seed, expected in ((1234, 1234), (None, None)):
            with self.subTest(seed=seed):
                instruction = Mock(image=None, image_2=None, temperature=None, top_p=None, seed=seed)
                instruction.to_messages.return_value = [{"role": "user", "content": "test"}]
                response = MagicMock()
                response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"result"},"finish_reason":"stop"}]}'
                with patch.object(openai, "urlopen", return_value=response) as request, \
                     patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
                     patch.object(openai, "_log_multimodal_messages"):
                    backend.generate(instruction)
                self.assertEqual(json.loads(request.call_args.args[0].data).get("seed"), expected)

    def test_wrapped_socket_timeout_has_actionable_error(self):
        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test", "timeout": 37,
        })
        instruction = SimpleNamespace(
            image=None, image_2=None, image_3=None, image_4=None,
            unlimited_tokens=False, max_tokens=None, diagnostic_context={},
            diagnostic_stage="timeout-test", system_message="system", user_message="test",
            to_messages=lambda: [{"role": "user", "content": "test"}],
        )
        with patch.object(openai, "urlopen", side_effect=URLError(TimeoutError("timed out"))), \
             patch.object(openai, "log_request"), patch.object(openai, "_log_multimodal_messages"), \
             self.assertRaisesRegex(openai.BackendGenerationError, "within 37 seconds"):
            backend.generate(instruction)

    def test_activity_callback_enables_streaming_and_exposes_request_and_live_text(self):
        class StreamingResponse:
            headers = {"Content-Type": "text/event-stream; charset=utf-8"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def __iter__(self):
                chunks = [
                    {"choices": [{"delta": {"role": "assistant"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"reasoning_content": "visible analysis"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"content": "hello "}, "finish_reason": None}]},
                    {"choices": [{"delta": {"content": "world"}, "finish_reason": "stop"}]},
                ]
                lines = [f"data: {json.dumps(chunk)}\n\n".encode() for chunk in chunks]
                return iter(lines + [b"data: [DONE]\n\n"])

        events = []
        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test", "_activity_callback": events.append,
        })
        instruction = SimpleNamespace(
            image=None, image_2=None, image_3=None, image_4=None,
            unlimited_tokens=False, max_tokens=None, diagnostic_context={},
            diagnostic_stage="stream-test", system_message="exact system", user_message="exact user",
            to_messages=lambda: [
                {"role": "system", "content": "exact system"},
                {"role": "user", "content": "exact user"},
            ],
        )
        with patch.object(openai, "urlopen", return_value=StreamingResponse()) as send, \
             patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
             patch.object(openai, "_log_multimodal_messages"):
            self.assertEqual(backend.generate(instruction), "hello world")
        outgoing = json.loads(send.call_args.args[0].data)
        self.assertTrue(outgoing["stream"])
        self.assertEqual(events[0]["messages"], instruction.to_messages())
        self.assertEqual("".join(event.get("text", "") for event in events if event["type"] == "response_delta"), "hello world")
        self.assertEqual(next(event["text"] for event in events if event["type"] == "reasoning_delta"), "visible analysis")
        self.assertEqual(events[-1], {"type": "response_complete", "finish_reason": "stop"})

    def test_the_completion_event_carries_the_servers_token_counts(self):
        # llama.cpp sends "timings" with its last chunk, OpenAI-style servers "usage"; the result text never changes.
        for last in ({"timings": {"prompt_n": 120, "predicted_n": 7}}, {"usage": {"prompt_tokens": 120, "completion_tokens": 7}}):
            class StreamingResponse:
                headers = {"Content-Type": "text/event-stream"}
                __enter__ = lambda self: self
                __exit__ = lambda self, *_args: False

                def __iter__(self, last=last):
                    chunk = {"choices": [{"delta": {"content": "done"}, "finish_reason": "stop"}], **last}
                    return iter([f"data: {json.dumps(chunk)}\n\n".encode(), b"data: [DONE]\n\n"])

            events = []
            backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1", "model": "test",
                                                      "_activity_callback": events.append})
            instruction = SimpleNamespace(image=None, image_2=None, image_3=None, image_4=None, unlimited_tokens=False,
                                          max_tokens=None, diagnostic_context={}, diagnostic_stage="tokens-test",
                                          system_message="s", user_message="u",
                                          to_messages=lambda: [{"role": "user", "content": "u"}])
            with patch.object(openai, "urlopen", return_value=StreamingResponse()), \
                 patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
                 patch.object(openai, "_log_multimodal_messages"):
                self.assertEqual(backend.generate(instruction), "done")
            self.assertEqual(events[-1], {"type": "response_complete", "finish_reason": "stop",
                                          "tokens": {"prompt": 120, "completion": 7}})

    def test_structured_llama_cpp_requests_skip_hidden_thinking_but_free_text_keeps_the_setting(self):
        backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1", "model": "test", "_is_llama_cpp": True})
        response = MagicMock()
        response.__enter__.return_value.headers = {"Content-Type": "application/json"}
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"[]"},"finish_reason":"stop"}]}'
        for json_output in (True, False):
            with self.subTest(json_output=json_output), patch.object(openai, "urlopen", return_value=response) as send, \
                    patch.object(openai, "log_request"), patch.object(openai, "log_response"):
                backend.generate(contracts.PromptInstruction(system_message="Plan", user_message="[]", json_output=json_output))
                outgoing = json.loads(send.call_args.args[0].data)
                if json_output:
                    self.assertEqual(outgoing["chat_template_kwargs"], {"enable_thinking": False})
                else:
                    self.assertNotIn("chat_template_kwargs", outgoing)

    def test_private_request_is_flagged_for_the_live_inspector_but_kept_off_stdout_debug(self):
        events = []
        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test", "_activity_callback": events.append,
            "_is_llama_cpp": True,
        })
        instruction = contracts.PromptInstruction(system_message="SYNTHETIC_PRIVATE_RULE", user_message="Approved scene",
            diagnostic_context={"private_content": True}, diagnostic_stage="dataset:ideas", json_output=True,
            json_schema={"type": "string", "const": "SYNTHETIC_PRIVATE_SCHEMA"})
        response = MagicMock()
        response.__enter__.return_value.headers = {"Content-Type": "application/json"}
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"Original model result"},"finish_reason":"stop"}]}'
        with patch.object(openai, "urlopen", return_value=response) as send, \
             patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
             patch.object(openai, "_log_multimodal_messages") as debug:
            self.assertEqual(backend.generate(instruction), "Original model result")
        outgoing = json.loads(send.call_args.args[0].data)
        self.assertEqual(outgoing["messages"], instruction.to_messages())
        self.assertEqual(outgoing["response_format"]["json_schema"]["schema"], instruction.json_schema)
        request = next(event for event in events if event["type"] == "request")
        self.assertTrue(request["private_content"])
        self.assertEqual(request["messages"], instruction.to_messages())
        self.assertEqual(request["parameters"]["temperature"], outgoing["temperature"])
        debug.assert_not_called()

    def test_private_errors_keep_content_free_causes(self):
        from goated_prompter.diagnostics import private_error_message
        timeout = "The prompt engine did not respond within 90 seconds. Check that the engine is healthy."
        self.assertEqual(private_error_message(timeout), timeout)
        self.assertEqual(private_error_message("OpenAI-compatible backend returned HTTP 400: grammar echo PRIVATE"),
                         "OpenAI-compatible backend returned HTTP 400 (engine detail omitted for private content).")
        self.assertNotIn("PRIVATE", private_error_message('The prompt engine entered a repetition loop around "PRIVATE words".'))

    def test_private_transport_error_keeps_its_category_without_echoed_engine_text(self):
        class FailedStream:
            headers = {"Content-Type": "text/event-stream"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def __iter__(self):
                chunks = [{"choices": [{"delta": {"content": "Original partial scene"}, "finish_reason": None}]},
                          {"error": {"message": "SYNTHETIC_PRIVATE_RULE"}}]
                return iter(f"data: {json.dumps(chunk)}\n\n".encode() for chunk in chunks)
        from goated_prompter.local_jobs import Job
        job = Job()
        backend = openai.OpenAICompatibleBackend({"base_url": "http://127.0.0.1:8189/v1", "model": "test",
            "_activity_callback": job.record_llm_activity})
        instruction = contracts.PromptInstruction(system_message="SYNTHETIC_PRIVATE_RULE", user_message="Approved scene",
            diagnostic_context={"private_content": True}, diagnostic_stage="dataset:ideas")
        with patch.object(openai, "urlopen", return_value=FailedStream()), \
             patch.object(openai, "log_request"), patch.object(openai, "log_response"), \
             self.assertRaises(openai.BackendGenerationError) as error:
            backend.generate(instruction)
        self.assertNotIn("SYNTHETIC_PRIVATE_RULE", str(error.exception))
        self.assertIn("stream failed", str(error.exception))
        self.assertEqual(error.exception.partial_text, "Original partial scene")
        snapshot = job.snapshot()
        # Checkpointed event messages carry the category, never echoed engine text.
        self.assertNotIn("SYNTHETIC_PRIVATE_RULE", json.dumps(snapshot["events"]))
        self.assertIn("stream failed", snapshot["events"][-1]["message"])
        # The in-memory live inspector still shows what the model returned.
        self.assertEqual(snapshot["llm_trace"]["partial_text"], "Original partial scene")

    def test_streaming_repetition_loop_is_stopped_early(self):
        class RepeatingResponse:
            def __iter__(self):
                text = "A coherent opening, " + ", ".join(
                    f"no visible garment number {index}" for index in range(80)
                )
                chunk = {"choices": [{"delta": {"content": text}, "finish_reason": None}]}
                return iter([f"data: {json.dumps(chunk)}\n\n".encode()])

        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test",
        })
        with self.assertRaisesRegex(openai.BackendRunawayError, "repetition loop"):
            backend._stream_response(RepeatingResponse(), False, 3072)

    def test_streaming_loop_exposes_only_sentence_complete_pre_loop_prefix(self):
        prefix = "A coherent visual scene with distinct subject action and natural light."
        text = prefix + " " + ", ".join(f"no visible garment number {index}" for index in range(80))
        chunk = {"choices": [{"delta": {"content": text}, "finish_reason": None}]}
        response = [f"data: {json.dumps(chunk)}\n\n".encode()]
        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test",
        })
        with self.assertRaises(openai.BackendRunawayError) as caught:
            backend._stream_response(response, False, 3072)
        self.assertEqual(caught.exception.recoverable_text, prefix)

    def test_unfinished_stream_over_7000_characters_is_stopped_for_retry(self):
        class OversizedResponse:
            def __iter__(self):
                text = " ".join(f"unique{index}" for index in range(900))
                chunk = {"choices": [{"delta": {"content": text}, "finish_reason": None}]}
                return iter([f"data: {json.dumps(chunk)}\n\n".encode()])

        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test",
        })
        with self.assertRaisesRegex(openai.BackendRunawayError, "7,000 generated characters"):
            backend._stream_response(OversizedResponse(), False, 3072)

    def test_finished_stream_over_7000_characters_is_not_restarted(self):
        class FinishedResponse:
            def __iter__(self):
                text = " ".join(f"unique{index}" for index in range(900))
                chunk = {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}
                return iter([f"data: {json.dumps(chunk)}\n\n".encode()])

        backend = openai.OpenAICompatibleBackend({
            "base_url": "http://127.0.0.1:8189/v1", "model": "test",
        })
        result = backend._stream_response(FinishedResponse(), False, 3072)
        self.assertGreater(len(result), 7000)

    def test_repetition_detector_ignores_normal_detailed_prose(self):
        prose = " ".join(
            f"Section {index} describes a distinct visual feature with varied composition lighting texture and pose."
            for index in range(30)
        )
        self.assertIsNone(openai._repetition_issue(prose))


class FinalBudgetTests(unittest.TestCase):
    def instruction(self, max_tokens=None, hard_max_tokens=None):
        core = importlib.import_module(f"{PACKAGE}.features.builder.service")
        return contracts.PromptInstruction(
            "system", "user", max_tokens=max_tokens, hard_max_tokens=hard_max_tokens,
        )

    def outgoing(self, backend, instruction, finish_reason="stop"):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": "result"}, "finish_reason": finish_reason}],
        }).encode()
        with patch.object(openai, "urlopen", return_value=response) as send, \
             patch.object(openai, "log_request"), patch.object(openai, "log_response"):
            self.assertEqual(backend.generate(instruction), "result")
        return json.loads(send.call_args.args[0].data)

    def backend(self, **settings):
        return openai.OpenAICompatibleBackend({"base_url": "http://localhost:8189/v1", "model": "test", **settings})

    def test_maximum_final_floor_and_larger_config_budget(self):
        for configured in (768, 4096):
            backend = self.backend(max_tokens=configured)
            self.assertEqual(self.outgoing(backend, self.instruction(3072))["max_tokens"], max(configured, 3072))
            self.assertEqual(self.outgoing(backend, self.instruction())["max_tokens"], configured)

    def test_workflow_hard_limit_lowers_backend_budget_and_reports_looping(self):
        backend = self.backend(max_tokens=4096)
        instruction = replace(self.instruction(384, 384), unlimited_tokens=True)
        self.assertEqual(self.outgoing(backend, instruction)["max_tokens"], 384)

        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": "unfinished"}, "finish_reason": "length"}],
        }).encode()
        with patch.object(openai, "urlopen", return_value=response), \
             patch.object(openai, "log_request"), patch.object(openai, "_log_multimodal_messages"), \
             self.assertRaisesRegex(openai.BackendGenerationError, "may be looping"):
            backend.generate(instruction)

    def test_unlimited_remote_request_omits_cap_and_bypasses_coarse_budget_floor(self):
        backend = self.backend(max_tokens=768, context_size=4096)
        instruction = replace(self.instruction(4096), user_message="x" * 20000, unlimited_tokens=True)
        payload = self.outgoing(backend, instruction)
        self.assertNotIn("max_tokens", payload)
        self.assertEqual(payload["messages"], instruction.to_messages())
        # An uncapped workflow must not mutate the backend's other requests.
        self.assertEqual(self.outgoing(backend, self.instruction())["max_tokens"], 768)

    def test_qwen21_every_detail_level_sends_uncapped_requests(self):
        core = importlib.import_module(f"{PACKAGE}.features.builder.service")
        for length in ("Short", "Medium", "Detailed", "Maximum Detail", "Maximum"):
            instruction = core.assemble_instruction(contracts.GoatedPrompterRequest(
                idea="A red bicycle", target_model="Qwen2.1", prompt_length=length))
            with self.subTest(length=length):
                self.assertIsNone(instruction.max_tokens)
                self.assertTrue(instruction.unlimited_tokens)
                self.assertNotIn("max_tokens", self.outgoing(self.backend(max_tokens=768), instruction))
                self.assertEqual(self.outgoing(self.backend(max_tokens=768, _is_llama_cpp=True), instruction)["max_tokens"], -1)

    def test_builder_and_analysis_are_uncapped_and_alias_guidance_equal(self):
        core = importlib.import_module(f"{PACKAGE}.features.builder.service")
        backend = self.backend()
        instructions = [core.assemble_instruction(contracts.GoatedPrompterRequest.from_mapping({
            "idea": "portrait", "prompt_length": length,
        })) for length in ("Maximum", "Maximum Detail")]
        self.assertEqual(instructions[0], instructions[1])
        for instruction in instructions:
            self.assertNotIn("max_tokens", self.outgoing(backend, instruction))
        analysis = replace(self.instruction(), diagnostic_stage="evidence:image_4")
        self.assertEqual(self.outgoing(backend, analysis)["max_tokens"], 768)
        for length in ("Short", "Medium", "Detailed"):
            instruction = core.assemble_instruction(contracts.GoatedPrompterRequest(idea="portrait", prompt_length=length))
            self.assertNotIn("max_tokens", self.outgoing(backend, instruction))

    def test_context_cap_reserve_and_actionable_failure(self):
        backend = self.backend(context_size=8192, max_tokens=10000, context_reserve_tokens=2048)
        budget = self.outgoing(backend, self.instruction(3072))["max_tokens"]
        self.assertEqual(budget, 8192 - 2048 - 3)
        for context, text in ((4096, "user"), (8192, "x" * 20000)):
            with self.subTest(context=context):
                instruction = replace(self.instruction(3072), user_message=text)
                with patch.object(openai, "urlopen") as send:
                    with self.assertRaisesRegex(openai.BackendConfigurationError, "coarse input estimate.*Increase context size"):
                        self.backend(context_size=context).generate(instruction)
                send.assert_not_called()

    def test_local_session_uses_actual_transport_override_and_releases(self):
        local = importlib.import_module(f"{PACKAGE}.backends.local_llama_cpp")
        config = llama.LlamaCppLaunchConfig(
            executable=Path("llama-server"), model_path=Path("model.gguf"),
            mmproj_path=Path("mmproj.gguf"), host="127.0.0.1", port=8189,
            context_size=8192, image_min_tokens=1024, gpu_layers="auto",
            reasoning="off", keep_model_loaded=True, max_tokens=768,
            timeout=180, startup_timeout=180, temperature=0.3,
            alias="test", requested_model="Display label",
        )
        manager = Mock()
        owned = SimpleNamespace(config=replace(config, port=8190), process=SimpleNamespace(pid=42))
        manager.acquire.return_value = owned, {"reused": True, "restarted": False}
        with patch.object(llama.LlamaCppLaunchConfig, "from_mapping", return_value=config):
            backend = local.LocalLlamaCppBackend({}, process_manager=manager)
        with backend.generation_session() as client:
            self.assertIn(":8190/", client.url)
            self.assertEqual(client.context_size, 8192)
            self.assertEqual(self.outgoing(client, self.instruction())["max_tokens"], 768)
            self.assertEqual(self.outgoing(client, self.instruction(3072))["max_tokens"], 3072)
            unlimited = replace(self.instruction(4096), user_message="x" * 25000, unlimited_tokens=True)
            self.assertEqual(self.outgoing(client, unlimited)["max_tokens"], -1)
            core = importlib.import_module(f"{PACKAGE}.features.builder.service")
            references = importlib.import_module(f"{PACKAGE}.reference_map")
            evidence = importlib.import_module(f"{PACKAGE}.features.builder.evidence")
            request = contracts.GoatedPrompterRequest(
                idea="cinematic portrait wearing a coat", linked_references=True,
                prompt_length="Maximum Detail", image_4=object(),
                reference_map={key: "Image 4" for key, _label in references.REFERENCE_ATTRIBUTES},
            )
            resolved = references.resolve_reference_map(request)
            observed = evidence.parse_image_evidence(json.dumps({
                key: "Observed visual detail for " + label for key, label in references.REFERENCE_ATTRIBUTES
            }), "test")
            scene = evidence.build_resolved_scene(resolved, evidence_by_source={"Image 4": observed})
            instruction = core.assemble_instruction(request, resolved_scene=scene)
            self.assertEqual(self.outgoing(client, instruction)["max_tokens"], -1)
        manager.release.assert_called_once_with(owned, retain=False)

    def test_local_session_retains_the_model_only_after_success(self):
        local = importlib.import_module(f"{PACKAGE}.backends.local_llama_cpp")
        config = llama.LlamaCppLaunchConfig(
            executable=Path("llama-server"), model_path=Path("model.gguf"),
            mmproj_path=None, host="127.0.0.1", port=8189,
            context_size=8192, image_min_tokens=1024, gpu_layers="auto",
            reasoning="off", keep_model_loaded=False, max_tokens=768,
            timeout=180, startup_timeout=180, temperature=0.3,
            alias="test", requested_model="Display label",
        )
        manager = Mock()
        owned = SimpleNamespace(config=config, process=SimpleNamespace(pid=42))
        manager.acquire.return_value = owned, {"reused": False, "restarted": False}
        with patch.object(llama.LlamaCppLaunchConfig, "from_mapping", return_value=config):
            backend = local.LocalLlamaCppBackend({}, process_manager=manager)
        with backend.generation_session(retain=True):
            pass
        manager.release.assert_called_once_with(owned, retain=True)
        manager.release.reset_mock()
        with self.assertRaises(RuntimeError), backend.generation_session(retain=True):
            raise RuntimeError("stopped")
        manager.release.assert_called_once_with(owned, retain=False)

    def test_finish_reason_length_never_returns_partial_success(self):
        for tokens in (None, 3072):
            with self.assertRaisesRegex(openai.BackendGenerationError, "truncated.*Increase max_tokens and context size"):
                self.outgoing(self.backend(), self.instruction(tokens), finish_reason="length")

    def test_unlimited_request_still_rejects_context_truncation_with_accurate_error(self):
        with self.assertRaisesRegex(openai.BackendGenerationError, "no application token cap.*context size"):
            self.outgoing(self.backend(), replace(self.instruction(), unlimited_tokens=True), finish_reason="length")

    def test_base_validates_third_and_fourth_images(self):
        base = importlib.import_module(f"{PACKAGE}.backends.base")
        class TextBackend(base.GoatedPrompterBackend):
            def generate(self, instruction):
                return "unused"
        for field in ("image_3", "image_4"):
            with self.assertRaises(base.BackendCapabilityError):
                TextBackend().validate_instruction(replace(self.instruction(), **{field: object()}))


if __name__ == "__main__":
    unittest.main()
