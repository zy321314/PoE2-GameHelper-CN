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
