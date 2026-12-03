"""Offline SDK-envelope boundary tests. No Slack tokens or network calls."""

import asyncio
from types import SimpleNamespace

from app.slack_socket import dispatch, handle_request


class Bridge:
    def __init__(self):
        self.enabled = True
        self.admin = False
        self.fail = False
        self.slow = False
        self.jobs = {}
        self.commands = []
        self.actions = []

    async def slack_context(self, team, channel, user):
        if (team, channel, user) != ("T1", "C1", "U1"):
            return None
        return {
            "enabled": self.enabled,
            "is_admin": self.admin,
            "workspace_id": "w1",
            "bot_user_id": "B1",
        }

    async def enqueue_slack(self, **kwargs):
        if self.fail:
            raise RuntimeError("queue failed")
        if self.slow:
            await asyncio.sleep(10)
        self.jobs.setdefault(kwargs["event_id"], kwargs)

    async def slack_command(self, *args):
        self.commands.append(args)
        return {"text": "Mapped real domain result"}

    async def slack_action(self, *args):
        self.actions.append(args)
        return {"text": "Mapped action result"}


def request(kind="events_api", payload=None):
    return SimpleNamespace(
        type=kind,
        payload=payload
        or {
            "team_id": "T1",
            "event_id": "Ev1",
            "event": {
                "type": "message",
                "channel": "C1",
                "user": "U1",
                "text": "Tôi làm docs",
                "ts": "1795755600.000001",
                "thread_ts": "1795755500.000001",
            },
        },
        envelope_id="envelope1",
        accepts_response_payload=True,
    )


def invoke(bridge, req, *, web_client=None):
    responses = []
    sdk = SimpleNamespace(send_socket_mode_response=lambda response: responses.append(response))
    result = handle_request(
        sdk, req, bridge, response_factory=SimpleNamespace, web_client=web_client
    )
    return result, responses


def test_queue_failure_and_timeout_never_ack():
    bridge = Bridge()
    bridge.fail = True
    assert invoke(bridge, request()) == (False, [])
    bridge.fail = False
    bridge.slow = True
    assert invoke(bridge, request()) == (False, [])
    assert not bridge.jobs


def test_ack_after_durable_enqueue_and_retry_identity_thread_edit():
    bridge = Bridge()
    success, responses = invoke(bridge, request())
    assert success and len(responses) == len(bridge.jobs) == 1
    assert responses[0].envelope_id == "envelope1"
    assert invoke(bridge, request())[0] and len(bridge.jobs) == 1
    job = bridge.jobs["Ev1"]
    assert job["thread_id"] == "1795755500.000001"
    assert job["source_object_id"] == "C1:1795755600.000001"
    req = request()
    req.payload["event_id"] = "Ev2"
    req.payload["event"].update(
        subtype="message_changed",
        message={
            "user": "U1",
            "text": "Updated docs",
            "ts": "1795755600.000001",
            "edited": {"user": "U1", "ts": "1795755700.000001"},
        },
    )
    assert invoke(bridge, req)[0]
    assert bridge.jobs["Ev2"]["revision"] == "1795755700.000001"


def test_disabled_unknown_and_bot_do_not_enroll_or_enqueue():
    bridge = Bridge()
    bridge.enabled = False
    assert invoke(bridge, request())[0] and not bridge.jobs
    bridge.enabled = True
    for changes in ({"user": "UNMAPPED"}, {"bot_id": "BOT"}, {"user": "B1"}):
        req = request()
        req.payload["event"].update(changes)
        assert invoke(bridge, req)[0]
    assert not bridge.jobs


def test_slash_enforces_enabled_and_admin_and_exact_command():
    bridge = Bridge()
    payload = {
        "team_id": "T1",
        "channel_id": "C1",
        "user_id": "U1",
        "command": "/followthrough",
        "text": "pause",
    }
    assert invoke(bridge, request("slash_commands", payload))[0]
    assert not bridge.commands
    payload["text"] = "mine"
    bridge.enabled = False
    assert invoke(bridge, request("slash_commands", payload))[0] and not bridge.commands
    bridge.enabled = True
    assert invoke(bridge, request("slash_commands", payload))[0] and len(bridge.commands) == 1
    payload["command"] = "/other"
    assert invoke(bridge, request("slash_commands", payload)) == (False, [])


def test_interaction_action_guard_and_modal_never_queues_without_confirmation():
    bridge = Bridge()
    payload = {
        "type": "block_actions",
        "team": {"id": "T1"},
        "channel": {"id": "C1"},
        "user": {"id": "U1"},
        "actions": [{"action_id": "followthrough_accept", "value": "{}"}],
    }
    asyncio.run(dispatch(bridge, request("interactive", payload)))
    assert len(bridge.actions) == 1
    bridge.enabled = False
    asyncio.run(dispatch(bridge, request("interactive", payload)))
    assert len(bridge.actions) == 1
    payload.update(type="view_submission", view={"private_metadata": "forged"})
    assert invoke(bridge, request("interactive", payload))[0]
    assert not bridge.jobs


def test_action_ack_precedes_hanging_update_and_retry_conflict_is_acknowledged():
    import threading

    from fastapi import HTTPException

    bridge = Bridge()
    acked, release = threading.Event(), threading.Event()
    responses = []

    class HangingWeb:
        def chat_update(self, **kwargs):
            assert acked.is_set()
            release.wait(timeout=5)

    payload = {
        "type": "block_actions",
        "team": {"id": "T1"},
        "channel": {"id": "C1"},
        "user": {"id": "U1"},
        "message": {"ts": "1795755600.000099"},
        "actions": [{"action_id": "followthrough_accept", "value": "{}"}],
    }

    def ack(response):
        assert len(bridge.actions) == 1
        responses.append(response)
        acked.set()

    sdk = SimpleNamespace(send_socket_mode_response=ack)
    try:
        assert (
            handle_request(
                sdk,
                request("interactive", payload),
                bridge,
                response_factory=SimpleNamespace,
                web_client=HangingWeb(),
            )
            is True
        )
        assert len(responses) == 1
    finally:
        release.set()

    async def reviewed(*args):
        raise HTTPException(409, "PROPOSAL_ALREADY_REVIEWED")

    bridge.slack_action = reviewed
    ok, retry_responses = invoke(bridge, request("interactive", payload))
    assert ok and len(retry_responses) == 1
    assert retry_responses[0].payload["response_type"] == "ephemeral"


def test_block_actions_updates_slack_message_and_survives_update_error():
    bridge = Bridge()
    updates = []

    class FakeWeb:
        def chat_update(self, **kwargs):
            updates.append(kwargs)

    payload = {
        "type": "block_actions",
        "team": {"id": "T1"},
        "channel": {"id": "C1"},
        "user": {"id": "U1"},
        "message": {
            "ts": "1795755600.000099",
            "blocks": [
                {"type": "section", "text": {"type": "plain_text", "text": "old"}},
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "Nguồn"},
                            "url": "https://slack.com/x",
                        },
                        {"type": "button", "action_id": "followthrough_accept", "value": "{}"},
                    ],
                },
            ],
        },
        "actions": [{"action_id": "followthrough_accept", "value": "{}"}],
    }
    ok, responses = invoke(bridge, request("interactive", payload), web_client=FakeWeb())
    assert ok and len(responses) == 1 and len(updates) == 1
    assert updates[0]["channel"] == "C1" and updates[0]["ts"] == "1795755600.000099"
    assert updates[0]["text"] == "Mapped action result"
    assert len(updates[0]["blocks"]) == 2 and len(updates[0]["blocks"][1]["elements"]) == 1
    assert updates[0]["blocks"][1]["elements"][0]["url"] == "https://slack.com/x"

    class FailingWeb:
        def chat_update(self, **kwargs):
            raise RuntimeError("slack chat.update failed")

    ok2, responses2 = invoke(bridge, request("interactive", payload), web_client=FailingWeb())
    assert ok2 and len(responses2) == 1
