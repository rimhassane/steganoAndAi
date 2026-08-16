import kagglehub
import os


def print_structure(path, max_level=2):
    for root, dirs, files in os.walk(path):
        level = root.replace(path, '').count(os.sep)
        if level < max_level:
            indent = '  ' * level
            print(f"{indent}{os.path.basename(root)}/")
        else:
            del dirs[:]  # ne pas descendre plus bas



path1 = kagglehub.dataset_download("birdy654/cifake-real-and-ai-generated-synthetic-images")
print("Dataset CIFAKE téléchargé ici :", path1)
print_structure(path1)

# ── Dataset 2 : AI vs Human-Generated Images pour le test ─────────────────────────────────
path2 = kagglehub.dataset_download("alessandrasala79/ai-vs-human-generated-dataset")
print("\nDataset AI vs Human téléchargé ici :", path2)
print_structure(path2)