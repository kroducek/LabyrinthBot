"""Stav jedné postavy. Po vyřazení zůstává u těla i nevyzvednutý inventář."""

from dataclasses import dataclass, field
from typing import Protocol


class Member(Protocol):
    id: int
    display_name: str


INNOCENTS = ("detektiv", "doktor", "skaut", "technik", "blázen")
KILLERS = ("manipulátor", "pastičkář", "sériový vrah")

ABILITIES = {
    "detektiv": "Po dvou přesunech můžeš jednou vystřelit na hráče ve stejné místnosti. Vezmi do ruky pistoli.",
    "doktor": "Jednou za hru můžeš oživit hráče u jeho těla. Zůstane mu vše, co ostatní nesebrali.",
    "skaut": "Vidíš směr k nejbližší nevyřešené svatyni, poté ke strojovně. Pozor na manipulátora.",
    "technik": "Vidíš polohu strojovny a jednou můžeš nahradit kanystr opravou přímo u generátoru.",
    "blázen": "Věříš, že jsi skaut. Tvůj kompas ukazuje špatný směr.",
    "manipulátor": "Znáš skauty. Pokud s nimi sdílíš místnost, jejich kompas lže.",
    "pastičkář": "Polož jednu past na cestu. Další příchozí v ní uvázne na 45 s. Můžeš ho zabít i před svědky.",
    "sériový vrah": "Po dvou přesunech můžeš jednou zabít dvě oběti ve stejné místnosti i před svědky.",
}


@dataclass
class Player:
    member: Member
    role: str
    room: str
    inventory: list[str] = field(default_factory=list)
    equipped: str | None = None
    alive: bool = True
    escaped: bool = False
    moves: int = 0
    used: bool = False
    trapped_until: float = 0
    visits: set[str] = field(default_factory=set)
    actions: set[str] = field(default_factory=set)

    @property
    def id(self):
        return self.member.id

    @property
    def killer(self):
        return self.role in KILLERS

    @property
    def shown_role(self):
        return "skaut" if self.role == "blázen" else self.role

    def consume(self, item):
        self.inventory.remove(item)
        if self.equipped == item and item not in self.inventory:
            self.equipped = None
