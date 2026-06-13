from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from src.scraper.pipeline import Pipeline


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="showdown-scraper",
        description="Pipeline de scraping y enriquecimiento de replays VGC",
    )
    parser.add_argument(
        "--output-dir", default="data",
        help="Directorio raíz de salida (default: data)",
    )
    parser.add_argument(
        "--calc-binary", default=None,
        help="Ruta al binario de la calculadora de daño (opcional)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Logging detallado",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # process
    p_process = sub.add_parser("process", help="Procesar uno o más IDs de replay")
    p_process.add_argument("ids", nargs="+", help="IDs de replay")
    p_process.add_argument("--force", action="store_true", help="Reprocesar aunque ya exista")

    # search
    p_search = sub.add_parser("search", help="Buscar replays por formato")
    p_search.add_argument("format", help="Formato (ej: gen9vgc2025recent)")
    p_search.add_argument("--limit", type=int, default=20, help="Máximo resultados")

    # batch
    p_batch = sub.add_parser("batch", help="Buscar y procesar lotes de replays")
    p_batch.add_argument("format", help="Formato a buscar")
    p_batch.add_argument("--limit", type=int, default=10, help="Resultados por página")
    p_batch.add_argument("--pages", type=int, default=1, help="Número de páginas")
    p_batch.add_argument("--force", action="store_true", help="Reprocesar aunque ya exista")

    # download (solo descargar, sin parsear)
    p_dl = sub.add_parser("download", help="Solo descargar logs de replay")
    p_dl.add_argument("ids", nargs="+", help="IDs de replay")

    # summary
    sub.add_parser("summary", help="Mostrar resumen del dataset")

    return parser


async def _cmd_process(args: argparse.Namespace) -> int:
    pipe = Pipeline(
        output_dir=args.output_dir,
        calc_binary=args.calc_binary,
    )
    stats = await pipe.process_ids(args.ids, force=args.force)
    print(f"Procesados: {stats.replays_processed}")
    print(f"Saltados:   {stats.replays_skipped}")
    print(f"Fallos:     {stats.replays_failed}")
    return 0 if stats.replays_failed == 0 else 1


async def _cmd_search(args: argparse.Namespace) -> int:
    pipe = Pipeline(output_dir=args.output_dir)
    ids = await pipe.downloader.search_replays(
        format=args.format, limit=args.limit,
    )
    if not ids:
        print("No se encontraron replays.")
        return 0
    for rid in ids:
        print(rid)
    print(f"\nTotal: {len(ids)} replays", file=sys.stderr)
    return 0


async def _cmd_batch(args: argparse.Namespace) -> int:
    pipe = Pipeline(
        output_dir=args.output_dir,
        calc_binary=args.calc_binary,
    )
    stats = await pipe.process_batch(
        format=args.format,
        limit=args.limit,
        pages=args.pages,
        force=args.force,
    )
    print(f"Encontrados:  {stats.replays_found}")
    print(f"Procesados:   {stats.replays_processed}")
    print(f"Saltados:     {stats.replays_skipped}")
    print(f"Fallos:       {stats.replays_failed}")
    if stats.errors:
        print("\nErrores:")
        for rid, err in stats.errors[:10]:
            print(f"  {rid}: {err}")
    return 0 if stats.replays_failed == 0 else 1


async def _cmd_download(args: argparse.Namespace) -> int:
    pipe = Pipeline(output_dir=args.output_dir)
    paths = await pipe.downloader.download_many(args.ids)
    for p in paths:
        print(p)
    print(f"\nDescargados: {len(paths)}/{len(args.ids)}", file=sys.stderr)
    return 0


async def _cmd_summary(args: argparse.Namespace) -> int:
    pipe = Pipeline(output_dir=args.output_dir)
    summary = pipe.summary()
    print(f"Total samples: {summary['total_samples']}")
    print(f"Total replays: {summary['total_replays']}")
    print(f"Formatos:      {summary['formats']}")
    print(f"Resultados:    {summary['results']}")
    return 0


_COMMANDS = {
    "process": _cmd_process,
    "search": _cmd_search,
    "batch": _cmd_batch,
    "download": _cmd_download,
    "summary": _cmd_summary,
}


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    handler = _COMMANDS.get(args.command)
    if handler is None:
        parser.print_help()
        return 1

    return asyncio.run(handler(args))


if __name__ == "__main__":
    sys.exit(main())
