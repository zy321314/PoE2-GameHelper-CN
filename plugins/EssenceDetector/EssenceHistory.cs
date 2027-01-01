namespace EssenceDetector
{
    using System;
    using System.Collections.Generic;
    using System.Numerics;

    // Only completed targets survive a portal trip. Never restore a live entity, a
    // previous scan, or a partly completed visit from a different area snapshot.
    internal sealed class EssenceCompletion
    {
        internal HashSet<uint> Ids { get; } = new();
        internal List<Vector2> Spots { get; } = new();
        internal HashSet<Vector2> EmptyTiles { get; } = new();
        internal bool Any => this.Ids.Count != 0 || this.Spots.Count != 0 || this.EmptyTiles.Count != 0;
    }

    // Both overlays keep a bounded, in-memory history keyed by the instance hash.
    internal sealed class EssenceHistory
    {
        private const int Capacity = 12;
        private readonly List<(string Hash, EssenceCompletion Result)> recent = new();

        internal static bool Matches(string? hash, string? scanned) => !string.IsNullOrWhiteSpace(hash) && hash != "0" &&
            string.Equals(hash, scanned, StringComparison.Ordinal);

        internal EssenceCompletion Enter(string? hash)
        {
            if (string.IsNullOrWhiteSpace(hash) || hash == "0") return new();
            int index = this.recent.FindIndex(row => string.Equals(row.Hash, hash, StringComparison.Ordinal));
            var result = index < 0 ? new EssenceCompletion() : this.recent[index].Result;
            if (index >= 0) this.recent.RemoveAt(index);
            this.recent.Add((hash, result));
            if (this.recent.Count > Capacity) this.recent.RemoveAt(0);
            return result;
        }

        internal void Clear() => this.recent.Clear();
    }
}
