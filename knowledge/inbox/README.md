# inbox

階層の正本（ルートの `learning/curriculum.yaml`）にまだ登録していない、新しいトピックの仮置き場。`inbox/{トピック}/` に、ほかのトピックと同じ形（[knowledge/AGENTS.md](../AGENTS.md)「トピックフォルダ」）で書く。

- concepts だけを開いていても書き始められるようにするための場所。`just lint` は未登録の警告を出す。
- 登録はルート（engineer-learn）で行う: 正本にトピックを足して `just sync` → このフォルダから `knowledge/{分野}/{単元}/{トピック}/` へ `git mv` → `just index`。
