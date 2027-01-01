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
        private readonly EssenceCompletion completed;
        private readonly Dictionary<uint, (Vector2 Position, int Misses)> seen = new();
        private readonly Dictionary<Vector2, int> tileVisits = new();

        internal EncounterTracker(EssenceCompletion? completed = null) => this.completed = completed ?? new();

        internal bool HasFinished => this.completed.Any;
        // Publish a fresh list on each scan. A previous render snapshot can still hold the old one.
        internal List<Vector2> LastKnownLocations { get; private set; } = new();

        internal static bool Near(Vector2 a, Vector2 b, float radius = ClusterRadius) =>
            a != Vector2.Zero && b != Vector2.Zero && Vector2.DistanceSquared(a, b) <= radius * radius;

        private bool Cleared(Vector2 p) => this.completed.Spots.Any(s => Near(s, p));

        private void Finish(uint id, Vector2 p)
        {
            if (id != 0)
            {
                this.completed.Ids.Add(id);
                if (this.seen.Remove(id, out var previous) && p == Vector2.Zero) p = previous.Position;
            }
            if (p != Vector2.Zero && !this.Cleared(p)) this.completed.Spots.Add(p);
        }

        internal List<DetectedEssenceEntity> Update(IEnumerable<DetectedEssenceEntity> observations,
            List<Vector2> tiles, Vector2 player, float linkRadius, float tileSize = 0)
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
            direct.RemoveAll(e => (this.completed.Ids.Contains(e.EntityId) || this.Cleared(e.GridPosition)) &&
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
            // TGT coordinates are tile origins. Draw the centre and match the whole
            // footprint, even when the crystal is in the far corner of a tile.
            float half = tileSize / 2;
            bool Covers(Vector2 centre, Vector2 pos) => tileSize <= 0 ? Near(centre, pos) : (pos != Vector2.Zero &&
                pos.X >= centre.X - half && pos.X < centre.X + half &&
                pos.Y >= centre.Y - half && pos.Y < centre.Y + half);
            var centres = tiles.Select(p => p + new Vector2(half)).Distinct().ToArray();
            tiles.Clear();
            foreach (var p in this.tileVisits.Keys.ToArray())
            {
                if (!centres.Contains(p)) this.tileVisits.Remove(p);
            }
            foreach (var p in centres)
            {
                if (this.completed.EmptyTiles.Contains(p) || this.completed.Spots.Any(q => Covers(p, q)) ||
                    direct.Any(e => Covers(p, e.GridPosition)) || remembered.Any(q => Covers(p, q)))
                {
                    this.tileVisits.Remove(p);
                    continue;
                }
                if (Near(player, p, VisitRadius))
                {
                    int count = this.tileVisits.GetValueOrDefault(p) + 1;
                    if (count >= MissingScans)
                    {
                        // An empty terrain hint must never suppress a late real entity.
                        this.completed.EmptyTiles.Add(p);
                        this.tileVisits.Remove(p);
                        continue;
                    }
                    this.tileVisits[p] = count;
                }
                else this.tileVisits.Remove(p);
                tiles.Add(p);
            }
            return active;
        }

        internal static List<DetectedEssenceEntity> ForDisplay(List<DetectedEssenceEntity> entities, bool hideDuplicate) =>
            !hideDuplicate ? entities : entities.Where(e => e.IsMonster || e.TotalModCount > 0 ||
                !entities.Any(m => m.IsMonster && m.TotalModCount > 0 && Near(m.GridPosition, e.GridPosition))).ToList();
    }
}
