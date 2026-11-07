"""
Diario de eventos del libro: append-only, con alta atomica (FASE_2_DISENO.md, seccion 3, F3.1).

El diario no interpreta los eventos ni los valida contra un estado: eso es del
libro (`ledger/book.py`), que aplica primero y agrega recien si cierra. El
diario asigna `seq` (empieza en 1, denso) y no ofrece ninguna forma de editar
ni de borrar lo que ya entro.

La Fase 5 agrega `SqliteJournal(Journal)` sin tocar el libro ni el loop; su
`append_batch` es una transaccion.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import replace
from typing import Protocol

from sr_aurum.ledger.events import EVENT_TYPES, LedgerEvent


class Journal(Protocol):
    """La interfaz del diario. Una implementacion no agrega metodos de edicion ni de borrado."""

    __slots__ = ()

    @abstractmethod
    def append(self, event: LedgerEvent) -> LedgerEvent:
        """Agrega un evento y lo devuelve con `seq` asignado."""

    @abstractmethod
    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]:
        """Alta atomica: entran todos, con `seq` consecutivos, o ninguno."""

    @abstractmethod
    def __iter__(self) -> Iterator[LedgerEvent]: ...

    @abstractmethod
    def since(self, seq: int) -> Iterator[LedgerEvent]:
        """Los eventos con `seq` mayor que `seq`, en orden."""

    @abstractmethod
    def __len__(self) -> int: ...


def _stamped(event: object, seq: int) -> LedgerEvent:
    """El evento con el `seq` del diario. El `seq` que traia se pisa: lo asigna el diario."""
    if type(event) not in EVENT_TYPES:
        raise TypeError(
            f"el diario recibe eventos del libro, llego {type(event).__name__}. "
            f"Validos: {[t.__name__ for t in EVENT_TYPES]}"
        )
    return replace(event, header=replace(event.header, seq=seq))  # type: ignore[attr-defined]


class MemoryJournal(Journal):
    """Lista append-only. No hay metodos de edicion ni de borrado. `seq` empieza en 1 y es denso."""

    __slots__ = ("_events",)

    def __init__(self) -> None:
        self._events: list[LedgerEvent] = []

    def append(self, event: LedgerEvent) -> LedgerEvent:
        stamped = _stamped(event, len(self._events) + 1)
        self._events.append(stamped)
        return stamped

    def append_batch(self, events: Sequence[LedgerEvent]) -> tuple[LedgerEvent, ...]:
        # Se sellan todos antes de agregar ninguno: si uno no es un evento, no entra nadie.
        first = len(self._events) + 1
        stamped = tuple(_stamped(event, first + i) for i, event in enumerate(events))
        self._events.extend(stamped)
        return stamped

    def __iter__(self) -> Iterator[LedgerEvent]:
        return iter(tuple(self._events))

    def since(self, seq: int) -> Iterator[LedgerEvent]:
        if type(seq) is not int or seq < 0:
            raise ValueError(f"since: seq tiene que ser un int >= 0, llego {seq!r}")
        # seq es denso desde 1: el evento con seq n esta en la posicion n - 1.
        return iter(tuple(self._events[seq:]))

    def __len__(self) -> int:
        return len(self._events)
