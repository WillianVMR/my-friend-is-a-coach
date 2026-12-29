"""The coach's routes in the language asked for, and what of them never is (decision D23;
step 11 of the languages): how a turn ended, what the coach was reading, a refusal, what
talking to it sends and a workout a message points at. The coach's reply, the athlete's
message and a conversation's title stay as written, even one that is an entry's English to
the letter. The turn is the real loop's with the stand-in provider; everything here is made
up.
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.coach import UNTITLED, sent_to_provider
from app.chat import store
from app.chat.contract import (
    Message,
    ProviderOverloaded,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
)
from app.db.models import ConversationMessage
from app.words.languages import Language
from app.words.wording import in_language
from tests.api import test_coach as talking
from tests.api.coach_made_up import (
    CONNECTED,
    CONVERSATIONS,
    NOW,
    a_conversation,
    an_athlete,
    blocks_of,
    events_of,
    messages_url,
    provide,
    stored_messages,
    turns_of,
)
from tests.api.test_calendar_in_words import in_each_language
from tests.api.test_coach import Talk, World
from tests.chat.standin import MODEL, Call, end

pytestmark = pytest.mark.db

make_world = talking.make_world
world = talking.world
talk = talking.talk


def asking(header: str | None) -> dict[str, str]:
    return {} if header is None else {"Accept-Language": header}


# --- what talking to the coach sends ------------------------------------------------------------

FIRST_AND_LAST_SENT = {
    "en": (
        "Your messages to the coach, its earlier replies in the same conversation, and the day"
        " the conversation started.",
        "Not read at all yet: your heart-rate weighting.",
    ),
    "pt": (
        "Suas mensagens ao treinador, as respostas anteriores dele na mesma conversa e o dia em"
        " que a conversa começou.",
        "Ainda não é lida de forma alguma: sua ponderação da frequência cardíaca.",
    ),
    "es": (
        "Tus mensajes al entrenador, sus respuestas anteriores en la misma conversación y el día"
        " en que empezó la conversación.",
        "Aún no se lee en absoluto: tu ponderación de la frecuencia cardíaca.",
    ),
}


@in_each_language
def test_what_is_sent_is_listed_in_the_language_asked_for(
    world: World, header: str | None, language: Language
) -> None:
    sent = world.client.get(talking.COACH, headers=asking(header)).json()["sent_to_provider"]

    assert (sent[0], sent[-1]) == FIRST_AND_LAST_SENT[language]
    assert sent == [in_language(one, language) for one in sent_to_provider()]
    # One by one, each has its words.
    assert all(
        (one == said) == (language == "en")
        for one, said in zip(sent, sent_to_provider(), strict=True)
    )


# --- a conversation -----------------------------------------------------------------------------

# Entries of the catalogs to the letter, as the coach or the athlete may write them.
ASKED = "The draft changes nothing"
REPLIED = "Reading your week"

A_CONVERSATION = {
    "en": {
        "ended": "The coach stopped here. Ask it to go on.",
        "tools": ["Reading your plan", "Reading where you stand"],
        "about": ["Untitled", "Long intervals", "Made-up easy ride"],
    },
    "pt": {
        "ended": "O treinador parou aqui. Peça a ele para continuar.",
        "tools": ["Lendo seu plano", "Lendo sua situação atual"],
        "about": ["Sem título", "Intervalos longos", "Made-up easy ride"],
    },
    "es": {
        "ended": "El entrenador se detuvo aquí. Pídele que continúe.",
        "tools": ["Leyendo tu plan", "Leyendo tu situación actual"],
        "about": ["Sin título", "Intervalos largos", "Made-up easy ride"],
    },
}


def a_stopped_turn(world: World, athlete: uuid.UUID) -> uuid.UUID:
    """A conversation whose one turn points at three workouts, read twice and was stopped at
    its bound on rounds."""
    conversation = a_conversation(world.engine, athlete)
    about = tuple(
        store.About(
            kind="activity" if title == UNTITLED else "planned_session",
            id=uuid.uuid7(),
            day=talking.FRIDAY,
            title=title,
        )
        for title in (UNTITLED, "Long intervals", "Made-up easy ride")
    )
    with Session(world.engine) as session, session.begin():
        user = store.append_message(
            session,
            conversation,
            Message(role="user", parts=(Text(ASKED),)),
            now=NOW,
            client_id=str(uuid.uuid4()),
            about=about,
        )
        store.name_conversation(session, conversation, ASKED)
        store.append_message(
            session,
            conversation,
            Message(
                role="assistant",
                parts=(
                    Text(REPLIED),
                    ToolCall("call-1", "get_plan", {}),
                    ToolCall("call-2", "get_athlete_state", {}),
                ),
                stop_reason="tool_use",
                model=MODEL,
            ),
            now=NOW,
            usage=talking.USAGE,
            unsupported_numbers=["250"],
        )
        store.end_turn(session, user.id, "rounds", now=NOW)
    return conversation


@in_each_language
def test_a_conversation_is_read_in_the_language_asked_for_but_for_what_was_written_in_it(
    world: World, header: str | None, language: str
) -> None:
    athlete = an_athlete(world.engine)
    conversation = a_stopped_turn(world, athlete)
    before = stored_messages(world.engine, athlete, conversation)

    shown = world.client.get(f"{CONVERSATIONS}/{conversation}", headers=asking(header)).json()
    listed = world.client.get(CONVERSATIONS, headers=asking(header)).json()["conversations"]

    asked, replied = shown["messages"]
    said = A_CONVERSATION[language]
    assert asked["ended"] == {"end": "rounds", "sentence": said["ended"]}
    assert replied["tools"] == said["tools"]
    assert [one["title"] for one in asked["about"]] == said["about"]
    # What the athlete and the coach wrote is nobody's to translate.
    assert (asked["text"], replied["text"]) == (ASKED, REPLIED)
    assert (shown["title"], [one["title"] for one in listed]) == (ASKED, [ASKED])
    assert replied["unsupported_numbers"] == ["250"]
    # The titles stored are said to the model at each turn: they are as they were.
    assert stored_messages(world.engine, athlete, conversation) == before
    assert [one.title for one in before[0].about] == A_CONVERSATION["en"]["about"]


# --- the stream of a turn -----------------------------------------------------------------------

A_STREAM = {
    "en": ("Reading your plan", "The model provider is overloaded"),
    "pt": ("Lendo seu plano", "O provedor do modelo está sobrecarregado"),
    "es": ("Leyendo tu plan", "El proveedor del modelo está sobrecargado"),
}


@in_each_language
def test_a_turn_streams_its_label_and_its_end_in_the_language_asked_for(
    talk: Talk, header: str | None, language: str
) -> None:
    provide(
        talk.world.app,
        [
            [
                TextPiece(REPLIED),
                ToolCallReady(ToolCall("call-1", "get_plan", {})),
                end("tool_use"),
            ],
            ProviderOverloaded(),
        ],
    )

    answer = talk.world.client.post(
        messages_url(talk.conversation), json=talking.a_body(), headers=asking(header)
    )

    label, ended = A_STREAM[language]
    assert events_of(blocks_of(answer.text)) == [
        ("text", {"text": REPLIED}),
        ("tool", {"label": label}),
        ("error", {"kind": "overloaded", "detail": ended, "retry_after_seconds": None}),
    ]


@in_each_language
def test_a_turn_cut_by_an_error_of_ours_says_so_in_the_language_asked_for(
    talk: Talk, header: str | None, language: str
) -> None:
    provide(talk.world.app, [RuntimeError("made up")])

    answer = talk.world.client.post(
        messages_url(talk.conversation), json=talking.a_body(), headers=asking(header)
    )

    (name, data) = events_of(blocks_of(answer.text))[-1]
    assert (name, data["kind"]) == ("error", "interrupted")
    assert (
        data["detail"]
        == {
            "en": "The coach's answer was interrupted by an error on the server",
            "pt": "A resposta do treinador foi interrompida por um erro no servidor",
            "es": "La respuesta del entrenador se interrumpió por un error en el servidor",
        }[language]
    )


# --- the refusals -------------------------------------------------------------------------------

REFUSED = {
    "en": {
        "conversation": "There is no such conversation",
        "running": "The coach is still answering in this conversation",
        "model": "This conversation was started with another model. Start a new one.",
        "workout": "A workout attached to this message is no longer there",
        "draft": "There is no such draft",
    },
    "pt": {
        "conversation": "Essa conversa não existe",
        "running": "O treinador ainda está respondendo nesta conversa",
        "model": "Esta conversa foi iniciada com outro modelo. Inicie uma nova.",
        "workout": "Um treino anexado a esta mensagem não está mais disponível",
        "draft": "Esse rascunho não existe",
    },
    "es": {
        "conversation": "Esa conversación no existe",
        "running": "El entrenador todavía está respondiendo en esta conversación",
        "model": "Esta conversación se inició con otro modelo. Inicia una nueva.",
        "workout": "Un entrenamiento adjunto a este mensaje ya no está disponible",
        "draft": "Ese borrador no existe",
    },
}


@in_each_language
def test_a_refusal_of_the_coachs_routes_is_said_in_the_language_asked_for(
    talk: Talk, header: str | None, language: str
) -> None:
    client = talk.world.client
    client.headers.update(asking(header))
    gone = uuid.uuid7()
    old = a_conversation(talk.world.engine, talk.athlete, model="another-made-up-model")

    refusals = {
        "conversation": client.get(f"{CONVERSATIONS}/{gone}"),
        "model": client.post(messages_url(old), json=talking.a_body()),
        "workout": client.post(
            messages_url(talk.conversation), json=talking.pointing(("activity", gone))
        ),
        "draft": client.post(f"{CONVERSATIONS}/{talk.conversation}/sessions-drafts/{gone}/use"),
    }
    turns = turns_of(talk.world.app)
    assert turns.take(talk.conversation)
    refusals["running"] = client.delete(f"{CONVERSATIONS}/{talk.conversation}")
    turns.release(talk.conversation)

    assert {name: one.json()["detail"] for name, one in refusals.items()} == REFUSED[language]


@in_each_language
def test_no_provider_is_refused_in_the_language_asked_for(
    make_world: Callable[..., World], header: str | None, language: str
) -> None:
    world = make_world(**{**CONNECTED, "anthropic_api_key": None})
    world.app.state.coach_provider = talking.not_configured

    refused = world.client.post(CONVERSATIONS, headers=asking(header))

    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        {
            "en": "The coach is not connected: no model provider is set",
            "pt": "O treinador não está conectado: nenhum provedor de modelo está definido",
            "es": ("El entrenador no está conectado: no hay ningún proveedor de modelo definido"),
        }[language],
    )


# --- what the model reads and what is stored ----------------------------------------------------

THE_TWO_ROWS_OWN = {"id", "conversation_id", "client_id"}


def rows_of(engine: Engine, conversation: uuid.UUID) -> list[dict[str, Any]]:
    """Every stored column of a conversation's messages, but the ids each has of its own."""
    table = ConversationMessage.__table__
    with Session(engine) as session:
        found = session.execute(
            select(*table.columns)
            .where(table.c.conversation_id == conversation)
            .order_by(table.c.seq)
        ).mappings()
        return [
            {name: value for name, value in row.items() if name not in THE_TWO_ROWS_OWN}
            for row in found
        ]


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_turn_gives_the_model_and_the_store_the_same_as_one_asked_for_in_english(
    talk: Talk, language: Language
) -> None:
    """The instructions, the tools, every message with the workouts' lines and the tools'
    results: byte for byte, in the first turn and in the one that reads it back."""
    engine, client = talk.world.engine, talk.world.client
    # The one title of ours an attached workout has: with no name it is `UNTITLED`.
    done = talking.an_activity(engine, talk.athlete)
    unknown = ToolCall("call-3", "no_such_tool", {})

    def two_turns(header: str) -> tuple[list[Call], list[dict[str, Any]]]:
        conversation = a_conversation(engine, talk.athlete)
        standin = provide(
            talk.world.app,
            [
                [
                    TextPiece(REPLIED),
                    ToolCallReady(ToolCall("call-1", "get_plan", {})),
                    ToolCallReady(ToolCall("call-2", "get_athlete_state", {})),
                    ToolCallReady(unknown),
                    end("tool_use"),
                ],
                [TextPiece("Ride easy."), end()],
                [TextPiece("As I said."), end()],
            ],
        )
        for body in (talking.pointing(("activity", done), text=ASKED), talking.a_body("And now?")):
            sent = client.post(messages_url(conversation), json=body, headers=asking(header))
            assert sent.status_code == 200, sent.text
            # Read in that language between the turns too.
            client.get(f"{CONVERSATIONS}/{conversation}", headers=asking(header))
        assert len(standin.calls) == 3
        return standin.calls, rows_of(engine, conversation)

    calls, rows = two_turns("en")
    asked_calls, asked_rows = two_turns(language)

    assert repr(asked_calls) == repr(calls)
    assert repr(asked_rows) == repr(rows)
    # What was compared holds sentences that have words.
    assert UNTITLED in repr(calls[0].messages)
    assert in_language(UNTITLED, language) not in repr(asked_calls)
