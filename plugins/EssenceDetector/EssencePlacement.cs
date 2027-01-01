namespace EssenceDetector
{
    using System.Numerics;
    using GameHelper.RemoteObjects.Components;
    using GameHelper.RemoteObjects.States.InGameStateObjects;

    // Also compiled into Radar so that both overlays place the same crystal at the same grid cell.
    internal static class EssencePlacement
    {
        internal static bool TryGet(Entity entity, float[][] heights, out Vector2 grid, out float height)
        {
            grid = default;
            height = 0;
            if (entity.TryGetComponent<Render>(out var render, false))
            {
                var p = render.GridPosition;
                if (p.X is > 0 and < 1_000_000 && p.Y is > 0 and < 1_000_000)
                {
                    grid = new Vector2(p.X, p.Y);
                    height = float.IsFinite(render.TerrainHeight) ? render.TerrainHeight : 0;
                    return true;
                }
            }
            if (!entity.TryGetComponent<Positioned>(out var positioned, false) || !positioned.TryReadGridPosition(out var cell) ||
                !EssenceMapProjection.TryGetCell(cell.X, cell.Y, heights, out grid, out height)) return false;
            return true;
        }
    }
}
