using EssenceDetector;
using System.Numerics;
using static EssenceDetector.EssenceDetectionSource;

var a = new Vector2(100f, 100f);
var b = new Vector2(200f, 200f);
int checks = 0;
void Check(bool ok, string test)
{
    if (!ok) throw new Exception(test);
    Console.WriteLine($"PASS {++checks}: {test}");
}
DetectedEssenceEntity Entity(uint id, Vector2 pos, bool alive = true, bool monster = false, bool sleeping = false, bool linked = false) => new()
{
    EntityId = id, GridPosition = pos, IsMonster = monster, IsAlive = alive, AssociatedByMonolithProximity = linked,
    Source = sleeping ? SleepingEntity : AwakeEntity, IsInteractable = !sleeping && !monster && alive,
    OtherMods = monster ? [new FormattedModEntry()] : [],
};
var tracker = new EncounterTracker();
var clue = new AreaEssenceSnapshot { ActiveSources = Preload, HasUnlocatedClue = true };
Check(!clue.HasEssence && clue.HasClues, "preload only is not an encounter");
Check(EssenceMapProjection.TryGetCell(1, 1, [[], [0, 7]], out var grid, out var height) &&
    grid == new Vector2(1.5f, 1.5f) && height == 7, "sleeping position from terrain cell");
Check(!EssenceMapProjection.TryGetCell(2, 1, [[], [0]], out _, out _) &&
    !EssenceMapProjection.TryGetCell(0, 0, [], out _, out _), "reject absent or out of range height data");
var tiles = new List<Vector2>{ a, a, b };
var first = tracker.Update([Entity(1, a, sleeping:true)], tiles, b, 20);
Check(first.Count == 1 && tiles.SequenceEqual([b]), "no duplicate tile markers");
var awake = tracker.Update([Entity(1, a), Entity(2, b), Entity(3, a, monster:true)], [], a, 20);
Check(EncounterTracker.ForDisplay(awake, true).Select(e => e.EntityId).SequenceEqual([2u, 3u]), "a nearby card does not hide other crystals");
var fight = tracker.Update([Entity(1, a, false), Entity(3, a, monster:true), Entity(2, b, sleeping:true)], [], a, 20);
Check(fight.Count == 2 && fight.Any(m => m.IsMonster), "opening a crystal keeps the live monster");
tiles = [a,b];
var dead = tracker.Update([Entity(3, a, false, true), Entity(2, b, sleeping:true), Entity(4, a, monster:true, linked:true)], tiles, a, 20);
Check(dead.Single().EntityId == 2 && tiles.Count == 0, "dead monster and unrelated rare removed, other crystal kept");
Check(tracker.Update([Entity(1, a, sleeping:true), Entity(3, a, monster:true, sleeping:true)], [a], a, 20).Count == 0,
    "sleeping cache cannot resurrect spent encounter");
Check(tracker.HasFinished, "clear evidence suppresses preload banner");
tracker = new();
Check(tracker.Update([Entity(1, a, sleeping:true)], [], b, 20).Count == 1 && !tracker.HasFinished, "area reset allows reused ids");
for (int i = 0; i < 8; i++) tracker.Update([], [], b, 20);
Check(!tracker.HasFinished, "leaving render range is not completion");
tracker.Update([], [], a, 20);
Check(!tracker.HasFinished, "one dropped observation is not completion");
for(int i = 0; i < 6; i++) tracker.Update([], [], a, 20);
Check(tracker.HasFinished, "persistent disappearance close to player retires marker");
tracker = new();
for(int i = 0; i < 6; i++) tracker.Update([], tiles = [a,b], a, 20);
Check(tiles.SequenceEqual([b]), "visited empty tile cleared individually");
Check(EssenceMatcher.IsDecoration("Metadata/Monsters/EssenceModDaemons/MonsterEssenceMod") &&
    !EssenceMatcher.IsDecoration("Metadata/MiscellaneousObjects/Monolith"), "persistent effects are not monsters");
Check(EssenceMapProjection.TryProjectGridToLargeMap(a, 0, b, 0, a, 1980, 1, 1, out var projected) &&
    projected.Y < a.Y && projected.X == a.X, "map projection and direction agree");
tracker = new();
tracker.Update([Entity(1, a), Entity(2, b)], [], b, 20);
var remaining = tracker.Update([Entity(2, b)], tiles = [a, b], b, 20);
var firstClue = new AreaEssenceSnapshot { LastKnownLocations = tracker.LastKnownLocations };
Check(remaining.Single().EntityId == 2 && tiles.Count == 0 && firstClue.LastKnownLocations.SequenceEqual([a]),
    "a distant unloaded crystal retains one distinct clue, without a duplicate tile");
Check(firstClue.HasClues && firstClue.HasMapClues && !firstClue.HasEssence, "last known position is not a live encounter");
tracker.Update([Entity(1, a, sleeping:true), Entity(2, b)], [], b, 20);
Check(tracker.LastKnownLocations.Count == 0 && firstClue.LastKnownLocations.Count == 1, "reacquisition retires clue without changing old snapshot");
tracker.Update([Entity(1, a, false), Entity(2, b)], [], b, 20);
Check(tracker.LastKnownLocations.Count == 0, "confirmed completion removes remembered marker immediately");
tracker = new();
tracker.Update([Entity(1, a)], [], b, 20);
for (int i = 0; i < 6; i++) tracker.Update([], [], a, 20);
Check(tracker.HasFinished && tracker.LastKnownLocations.Count == 0, "visiting a vanished target removes its clue");

// The host reports 23x23 grid tiles by their upper left corner. A crystal
// can be more than 15 units from the corner, or even from the centre.
var origin = new Vector2(92, 92);
var corner = new Vector2(114.5f, 114.5f);
var otherTile = origin + new Vector2(23, 0);
var otherCentre = otherTile + new Vector2(11.5f);
tracker = new();
tracker.Update([], tiles = [Vector2.Zero, origin, origin], b, 20, 23);
Check(tiles.SequenceEqual([new Vector2(11.5f), new Vector2(103.5f)]), "show tile centres once, including the edge of a map");
tracker.Update([Entity(71, corner, sleeping:true)], tiles = [origin, otherTile], b, 20, 23);
Check(tiles.SequenceEqual([otherCentre]), "a distant corner target suppresses only its own terrain hint");
tracker.Update([], tiles = [origin, otherTile], b, 20, 23);
Check(tiles.SequenceEqual([otherCentre]) && tracker.LastKnownLocations.SequenceEqual([corner]), "an unloaded target keeps its last location without a second tile");
tracker.Update([Entity(71, corner, false)], tiles = [origin, otherTile], b, 20, 23);
Check(tiles.SequenceEqual([otherCentre]) && tracker.LastKnownLocations.Count == 0, "a spent corner crystal removes the whole tile hint");
tracker = new();
for (int i = 0; i < 5; i++) tracker.Update([], [a], a, 20);
tracker.Update([], [], b, 20);
tracker.Update([], tiles = [a], a, 20);
Check(tiles.SequenceEqual([a]) && !tracker.HasFinished, "interrupted tile visits do not count as consecutive empties");
for (int i = 0; i < 5; i++) tracker.Update([], [a], a, 20);
Check(tracker.Update([Entity(72, a, sleeping:true)], [a], b, 20).Count == 1, "a late sleeping entity overrides a previously empty tile");

var history = new EssenceHistory();
tracker = new(history.Enter("A1"));
tracker.Update([Entity(1, a), Entity(2, b)], [], a, 20);
tracker.Update([Entity(1, Vector2.Zero, false)], [], a, 20);
Check(tracker.LastKnownLocations.SequenceEqual([b]), "a crystal that loses its position on opening clears its remembered spot");
var another = new EncounterTracker(history.Enter("B2"));
Check(!another.HasFinished && another.Update([Entity(1, a, sleeping:true)], [], b, 20).Count == 1,
    "a new map can reuse an id and coordinates from the previous map");
tracker = new(history.Enter("A1"));
Check(tracker.HasFinished && tracker.LastKnownLocations.Count == 0, "returning through a portal keeps only completed markers");
for (int i = 0; i < 8; i++)
{
    remaining = tracker.Update([Entity(1, a, sleeping:true), Entity(2, b, sleeping:true)], tiles = [a, b], b, 20);
    if (remaining.Count != 1 || remaining[0].EntityId != 2 || tiles.Count != 0) throw new Exception("sleeping cache resurrected a crystal");
}
Check(tracker.HasFinished && tracker.LastKnownLocations.Count == 0, "repeated stale sleeping copies cannot revive a completed encounter or hide a second target");
Check(tracker.Update([Entity(1, a), Entity(2, b, sleeping:true)], [], b, 20).Count == 2,
    "fresh interactable evidence still wins after an area return");
Check(!EssenceHistory.Matches("A1", "B2") && !EssenceHistory.Matches("", "") && !EssenceHistory.Matches("0", "0") &&
    EssenceHistory.Matches("A1", "A1"), "reuse preloads only for the same valid instance");
history.Enter("").Ids.Add(17);
history.Enter("0").Ids.Add(17);
Check(!history.Enter("").Any && !history.Enter("0").Any, "loading placeholders never get a shared history");
for (int i = 0; i < 20; i++) history.Enter("C" + i);
Check(!history.Enter("A1").Any, "old area entries are evicted");
history.Enter("A1").Ids.Add(1);
history.Clear();
Check(!history.Enter("A1").Any, "closing the game discards instance history");
