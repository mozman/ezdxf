# Created: 2019-02-15
# Copyright (c) 2019-2020, Manfred Moitzi
# License: MIT License
import pytest
from ezdxf.entities import Point
from ezdxf.entitydb import EntitySpace


class Entity:
    def __init__(self, value):
        self.value = value
        self.is_alive = True


@pytest.fixture
def space():
    return EntitySpace(Entity(p) for p in [1, 4, 5, 6, 76, -4, 7])


def test_init(space):
    assert len(EntitySpace()) == 0
    assert len(space) == 7


def test_existence(space):
    e = space[3]
    assert e in space

    assert len(space) == 7
    e.is_alive = False
    assert e not in space
    assert len(space) == 7, "still 7 items"

    space.purge()
    assert len(space) == 6, "removed dead entities"

    e = Entity(1)
    assert e not in space


def test_remove(space):
    e = space[3]
    space.remove(e)
    assert e not in space

    space.clear()
    assert len(space) == 0


@pytest.mark.parametrize(
    "order",
    [
        [0, 1, 2, 3, 4, 5, 6],
        [6, 5, 4, 3, 2, 1, 0],
        [1, 3, 5, 0, 2, 4, 6],
        [5, 0, 6, 3, 1, 4, 2],
    ],
)
def test_remove_entities_in_any_order(space, order):
    expected = list(space)
    for entity in [space[index] for index in order]:
        space.remove(entity)
        expected.remove(entity)
        assert list(space) == expected


@pytest.mark.parametrize("step", [1, 7, 90, 450, 700, -1, -7, -90, -450, -700])
def test_remove_entities_from_large_entity_space(step):
    # remove() searches near the location of the last removed entity first
    space = EntitySpace(Entity(value) for value in range(2000))
    expected = list(space)
    for entity in expected[::step]:
        space.remove(entity)
        expected.remove(entity)
    assert list(space) == expected


def test_remove_after_adding_and_inserting_entities(space):
    space.remove(space[5])
    first, last = Entity(100), Entity(200)
    space.insert(0, first)
    space.insert(len(space), last)
    space.remove(first)
    space.remove(last)
    assert [e.value for e in space] == [1, 4, 5, 6, 76, 7]


def test_remove_after_the_entity_space_shrinks(space):
    space.remove(space[6])
    for entity in space[2:]:
        entity.is_alive = False
    space.purge()
    space.remove(space[1])
    assert [e.value for e in space] == [1]


@pytest.mark.parametrize("index", [0, 1500])
def test_remove_destroyed_entity(index):
    space = EntitySpace(Point() for _ in range(2000))
    entity = space[index]
    entity.destroy()
    space.remove(entity)
    assert len(space) == 1999
    with pytest.raises(ValueError):
        space.remove(entity)


@pytest.mark.parametrize("index", [0, 3, 6])
def test_remove_entity_twice_raises_value_error(space, index):
    entity = space[index]
    space.remove(entity)
    with pytest.raises(ValueError):
        space.remove(entity)
    assert len(space) == 6


def test_remove_from_empty_entity_space_raises_value_error():
    with pytest.raises(ValueError):
        EntitySpace().remove(Entity(1))
