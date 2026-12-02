"""Compare real semantic and hash retrieval on a small, labelled paraphrase fixture."""
import argparse
import json
from pathlib import Path
import tempfile

from dotenv import load_dotenv

from backend.analyzer import analyze_source
from backend.services.embedding import EmbeddingService
from backend.services.knowledge import KnowledgeService
from backend.services.retrieval import RetrievalService

ROOT = Path(__file__).resolve().parents[1]


def evaluate(output):
    cases = json.loads((ROOT / 'eval/semantic_search_cases.json').read_text())
    report = {'dataset': '10 synthetic Python modules with paraphrased questions',
              'limitation': 'A small demo fixture, not a held-out real-world benchmark or proof of general accuracy.', 'runs': []}
    with tempfile.TemporaryDirectory(prefix='xray-semantic-eval-') as temporary:
        source = Path(temporary) / 'source'
        source.mkdir()
        for case in cases:
            (source / case['path']).write_text(case['code'])
        scanned = analyze_source(source, 'eval/semantic-demo', 'fixture')
        scanned.analysis_id = 'ee1122334455'
        for provider, strategy in [('hash', 'lexical'), ('openai', 'semantic'), ('openai', 'hybrid')]:
            embedding = EmbeddingService(provider=provider)
            # The two trained strategies reuse exactly the same stored code vectors.
            knowledge = KnowledgeService(Path(temporary) / provider, embedding)
            index = knowledge.index(scanned)
            retrieval = RetrievalService(knowledge, embedding, strategy)
            rows = []
            for case in cases:
                found = retrieval.retrieve(index, case['question'], k=20)
                paths = list(dict.fromkeys(chunk.path for chunk in found))[:5]
                rank = paths.index(case['path']) + 1 if case['path'] in paths else None
                rows.append({'question': case['question'], 'gold_path': case['path'], 'paths': paths, 'rank': rank})
            run = {'provider': embedding.name, 'strategy': strategy, 'questions': len(rows),
                'hit_at_1': sum(r['rank'] == 1 for r in rows) / len(rows),
                'hit_at_3': sum(r['rank'] is not None and r['rank'] <= 3 for r in rows) / len(rows),
                'mrr_at_5': sum(1 / r['rank'] if r['rank'] else 0 for r in rows) / len(rows), 'rows': rows}
            report['runs'].append(run)
            print(f"{strategy}: hit@1={run['hit_at_1']:.2f}, hit@3={run['hit_at_3']:.2f}, MRR@5={run['mrr_at_5']:.2f}", flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/retrieval-eval/results.json')
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    evaluate(args.output)
