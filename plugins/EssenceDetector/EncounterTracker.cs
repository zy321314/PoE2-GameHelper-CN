namespace EssenceDetector
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using System.Numerics;

    // Static files are clues about an area, never proof that an encounter is still available.
    // A crystal can remain in the world after activation. Its monster may still be fighting.
    internal sealed class EncounterTracker
    {
        private const float ClusterRadius = 15f;
        private const float VisitRadius = 32f;
        private const int MissingScans = 6;
        private readonly HashSet<uint> finishedIds = new();
        private readonly List<Vector2> finishedSpots = new();
        private readonly Dictionary<uint, (Vector2 Position, int Misses)> seen = new();
        private readonly Dictionary<Vector2, int> tileVisits = new();

        internal bool HasFinished => this.finishedIds.Count != 0 || this.finishedSpots.Count != 0;
        // Publish a fresh list on each scan. A previous render snapshot can still hold the old one.
        internal List<Vector2> LastKnownLocations { get; private set; } = new();

        internal static bool Near(Vector2 a, Vector2 b, float radius = ClusterRadius) =>
            a != Vector2.Zero && b != Vector2.Zero && Vector2.DistanceSquared(a, b) <= radius * radius;

        private bool Cleared(Vector2 p) => this.finishedSpots.Any(s => Near(s, p));

        private void Finish(uint id, Vector2 p)
        {
            if (id != 0)
            {
                this.finishedIds.Add(id);
                if (this.seen.Remove(id, out var previous) && p == Vector2.Zero) p = previous.Position;
            }
            if (p != Vector2.Zero && !this.Cleared(p)) this.finishedSpots.Add(p);
        }

        internal List<DetectedEssenceEntity> Update(IEnumerable<DetectedEssenceEntity> observations,
            List<Vector2> tiles, Vector2 player, float linkRadius)
        {
            var direct = new List<DetectedEssenceEntity>();
            var linked = new List<DetectedEssenceEntity>();
            foreach (var e in observations)
            {
                if (e.AssociatedByMonolithProximity)
                {
                    if (e.IsAlive) linked.Add(e);
                    continue;
                }
                if (!e.IsAlive)
                {
                    this.Finish(e.EntityId, e.GridPosition);
                    continue;
                }
                direct.Add(e);
            }

            // A current, interactable crystal or a live awake monster outranks an old location.
            // A stale sleeping copy of an opened crystal or a corpse must not resurrect it.
            direct.RemoveAll(e => (this.finishedIds.Contains(e.EntityId) || this.Cleared(e.GridPosition)) &&
                !(e.Source == EssenceDetectionSource.AwakeEntity && (e.IsMonster || e.IsInteractable)));
            foreach (var e in direct)
            {
                if (e.EntityId != 0 && e.GridPosition != Vector2.Zero)
                    this.seen[e.EntityId] = (e.GridPosition, 0);
            }
            // Out-of-range unloading and one bad sample are not a kill. Retire a vanished
            // encounter only after consecutive scans while the player is still at its location.
            foreach (var (id, last) in this.seen.ToArray())
            {
                if (direct.Any(e => e.EntityId == id)) continue;
                int misses = Near(player, last.Position, VisitRadius) ? last.Misses + 1 : 0;
                if (misses >= MissingScans) this.Finish(id, last.Position);
                else this.seen[id] = (last.Position, misses);
            }
            var active = new List<DetectedEssenceEntity>(direct);
            active.AddRange(linked.Where(m => direct.Any(c => !c.IsMonster && Near(m.GridPosition, c.GridPosition, linkRadius))));
            var remembered = new List<Vector2>();
            foreach (var (pos, _) in this.seen.Values)
            {
                if (this.Cleared(pos) || direct.Any(e => Near(e.GridPosition, pos)) || remembered.Any(p => Near(p, pos))) continue;
                remembered.Add(pos);
            }
            this.LastKnownLocations = remembered;
            foreach (var p in tiles.Distinct())
            {
                if (this.Cleared(p)) continue;
                if (!Near(player, p, VisitRadius) || direct.Any(e => Near(e.GridPosition, p)))
                {
                    this.tileVisits.Remove(p);
                    continue;
                }
                int count = this.tileVisits.GetValueOrDefault(p) + 1;
                if (count >= MissingScans) this.Finish(0, p);
                else this.tileVisits[p] = count;
            }
            var unique = new HashSet<Vector2>();
            tiles.RemoveAll(p => !unique.Add(p) || this.Cleared(p) || direct.Any(e => Near(e.GridPosition, p)) || remembered.Any(q => Near(p, q)));
            return active;
        }

        internal static List<DetectedEssenceEntity> ForDisplay(List<DetectedEssenceEntity> entities, bool hideDuplicate) =>
            !hideDuplicate ? entities : entities.Where(e => e.IsMonster || e.TotalModCount > 0 ||
                !entities.Any(m => m.IsMonster && m.TotalModCount > 0 && Near(m.GridPosition, e.GridPosition))).ToList();
    }
}
