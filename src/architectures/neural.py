"""Neural architectures for tabular, transaction-sequence and TabBERT inputs."""


import torch
from torch import nn
from torch.nn import functional as F


MODEL_TYPES = {
    "mlp": "tabular", "tabm": "tabular", "lstm": "sequential",
    "toloka_transformer": "sequential",
    "tabbert_mlp": "tokenized", "tabbert_lstm": "tokenized",
    "tabbert_tabm": "tokenized", "tabbert_transformer": "tokenized",
}


class FieldEmbeddings(nn.Module):
    def __init__(self, cardinalities, width):
        super().__init__()
        self.layers = nn.ModuleList(nn.Embedding(size, width, padding_idx=0)
                                    for size in cardinalities)

    def forward(self, categories):
        return torch.stack([layer(categories[..., index])
                            for index, layer in enumerate(self.layers)], dim=-2)


class BatchEnsembleLinear(nn.Module):
    """Shared matrix with separate input, output and bias factors per member."""

    def __init__(self, n_in, n_out, members):
        super().__init__()
        self.weight = nn.Linear(n_in, n_out, bias=False)
        self.input_scale = nn.Parameter(torch.empty(members, n_in).bernoulli_(0.5).mul_(2).sub_(1))
        self.output_scale = nn.Parameter(torch.ones(members, n_out))
        self.bias = nn.Parameter(torch.zeros(members, n_out))

    def forward(self, inputs):
        return self.weight(inputs * self.input_scale) * self.output_scale + self.bias


class TabMHead(nn.Module):
    def __init__(self, n_in, width, members, dropout):
        super().__init__()
        self.layers = nn.Sequential(
            BatchEnsembleLinear(n_in, width, members), nn.ReLU(), nn.Dropout(dropout),
            BatchEnsembleLinear(width, width, members), nn.ReLU(), nn.Dropout(dropout),
            BatchEnsembleLinear(width, 1, members),
        )

    def forward(self, values):
        return self.layers(values.unsqueeze(1)).squeeze(-1)


def dense_head(n_in, width, dropout):
    return nn.Sequential(nn.Linear(n_in, width), nn.GELU(), nn.Dropout(dropout),
                         nn.Linear(width, width), nn.GELU(), nn.Dropout(dropout),
                         nn.Linear(width, 1), nn.Flatten(0, 1))


class TabularNetwork(nn.Module):
    def __init__(self, numeric_width, cardinalities, width, members, dropout, ensemble):
        super().__init__()
        self.embedding = FieldEmbeddings(cardinalities, 8)
        n_in = numeric_width + len(cardinalities) * 8
        self.head = TabMHead(n_in, width, members, dropout) if ensemble else dense_head(n_in, width, dropout)

    def forward(self, numeric, categories):
        return self.head(torch.cat((numeric, self.embedding(categories).flatten(-2)), dim=-1))


class CausalSequence(nn.Module):
    def __init__(self, width, heads, depth, dropout, max_length=129):
        super().__init__()
        self.heads = heads
        self.position = nn.Embedding(max_length, width)
        layer = nn.TransformerEncoderLayer(width, heads, width * 4, dropout, "gelu",
                                           batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, depth, enable_nested_tensor=False,
                                             norm=nn.LayerNorm(width))

    def forward(self, values, valid, causal=True):
        steps = values.shape[1]
        index = torch.arange(steps, device=values.device)
        positions = self.position(index + self.position.num_embeddings - steps)
        diagonal = index[:, None] == index[None, :]
        forbidden = ~valid[:, None, :] & ~diagonal
        if causal:
            forbidden = forbidden | (index[None, :] > index[:, None])
        bias = forbidden.repeat_interleave(self.heads, dim=0)
        return self.encoder(values + positions, mask=bias)


class LSTMEncoder(nn.Module):
    def __init__(self, width, dropout, depth):
        super().__init__()
        self.lstm = nn.LSTM(width, width, depth, batch_first=True, dropout=dropout if depth > 1 else 0)

    def forward(self, values, valid):
        lengths = valid.sum(dim=1)
        positions = torch.arange(values.shape[1], device=values.device)[None, :]
        positions = (positions + values.shape[1] - lengths[:, None]).clamp(max=values.shape[1] - 1)
        aligned = values.gather(1, positions[..., None].expand_as(values))
        packed = nn.utils.rnn.pack_padded_sequence(aligned, lengths.cpu(), batch_first=True,
                                                  enforce_sorted=False)
        _, (hidden, _) = self.lstm(packed)
        return hidden[-1]


class TransactionEncoder(nn.Module):
    """Mix field embeddings and add a numeric projection for each transaction."""

    def __init__(self, numeric_width, cardinalities, width, dropout, mix_fields):
        super().__init__()
        self.embeddings = FieldEmbeddings(cardinalities, 16)
        self.field_attention = (
            nn.TransformerEncoderLayer(16, 4, 64, dropout, "gelu", batch_first=True)
            if mix_fields else None
        )
        self.field_projection = nn.Sequential(nn.Linear(len(cardinalities) * 16, width),
                                              nn.GELU(), nn.Linear(width, width))
        self.numeric_projection = nn.Sequential(nn.Linear(numeric_width, width),
                                                nn.GELU(), nn.Linear(width, width))

    def forward(self, numeric, categories):
        fields = self.embeddings(categories)
        if self.field_attention is not None:
            shape = fields.shape
            fields = self.field_attention(fields.reshape(-1, *shape[-2:])).reshape(shape)
        return self.field_projection(fields.flatten(-2)) + self.numeric_projection(numeric)


class SequentialNetwork(nn.Module):
    def __init__(self, numeric_width, cardinalities, width, heads, depth, dropout, transformer):
        super().__init__()
        self.transformer = transformer
        self.fields = TransactionEncoder(numeric_width, cardinalities, width, dropout, transformer)
        self.sequence = (CausalSequence(width, heads, depth, dropout) if transformer
                         else LSTMEncoder(width, dropout, depth))
        self.output = nn.Linear(width, 1)

    def forward(self, numeric, categories, valid):
        values = self.sequence(self.fields(numeric, categories), valid)
        if self.transformer:
            values = values[:, -1]
        return self.output(values).squeeze(-1)


class TabBERTEncoder(nn.Module):
    """Hierarchical field and transaction Transformer for masked field pretraining."""

    def __init__(self, cardinalities, width=64, heads=4, depth=2, dropout=0.1):
        super().__init__()
        self.embeddings = FieldEmbeddings([size + 1 for size in cardinalities], 16)
        self.field_types = nn.Parameter(torch.zeros(len(cardinalities), 16))
        self.field_attention = nn.TransformerEncoderLayer(16, 4, 64, dropout, "gelu", batch_first=True)
        self.transaction = nn.Linear(len(cardinalities) * 16, width)
        self.temporal = CausalSequence(width, heads, depth, dropout)

    def forward(self, tokens, valid, causal=True):
        fields = self.embeddings(tokens) + self.field_types
        shape = fields.shape
        fields = self.field_attention(fields.reshape(-1, *shape[-2:])).reshape(shape)
        return self.temporal(self.transaction(fields.flatten(-2)), valid, causal=causal)


class MaskedPretraining(nn.Module):
    def __init__(self, encoder, cardinalities, width):
        super().__init__()
        self.encoder = encoder
        self.decoders = nn.ModuleList(nn.Linear(width, size) for size in cardinalities)
        self.register_buffer("mask_ids", torch.tensor(cardinalities))

    def forward(self, tokens, valid):
        selected = (torch.rand_like(tokens, dtype=torch.float32) < 0.15) & valid[..., None] & (tokens >= 2)
        masked = torch.where(selected, self.mask_ids, tokens)
        values = self.encoder(masked, valid, causal=False)
        loss = values.sum() * 0
        for field, decoder in enumerate(self.decoders):
            wanted = selected[..., field]
            if wanted.any():
                loss = loss + F.cross_entropy(decoder(values[wanted]), tokens[..., field][wanted], reduction="sum")
        return loss / selected.sum().clamp_min(1)


class TabBERTPredictor(nn.Module):
    def __init__(self, encoder, head, encoder_width, width, heads, depth, members, dropout):
        super().__init__()
        self.encoder = encoder
        for parameter in self.encoder.parameters():
            parameter.requires_grad_(False)
        self.head_kind = head
        if head == "mlp":
            self.head = dense_head(encoder_width, width, dropout)
        elif head == "tabm":
            self.head = TabMHead(encoder_width, width, members, dropout)
        else:
            self.head = (LSTMEncoder(encoder_width, dropout, depth) if head == "lstm"
                         else CausalSequence(encoder_width, heads, depth, dropout))
            self.output = nn.Linear(encoder_width, 1)

    def forward(self, tokens, valid):
        self.encoder.eval()
        with torch.no_grad():
            values = self.encoder(tokens, valid)
        if self.head_kind in ("mlp", "tabm"):
            return self.head(values[:, -1])
        values = self.head(values, valid)
        if self.head_kind == "transformer":
            values = values[:, -1]
        return self.output(values).squeeze(-1)


def model_factory(kind, numeric_width, cardinalities, parameters, pretraining=None):
    width = parameters.get("width", 64)
    heads = parameters.get("heads", 4)
    depth = parameters.get("depth", 2)
    dropout = parameters.get("dropout", 0.1)
    members = parameters.get("members", 8)
    representation = MODEL_TYPES[kind]
    if representation == "tabular":
        return TabularNetwork(numeric_width, cardinalities, width, members, dropout, kind == "tabm")
    if representation == "sequential":
        return SequentialNetwork(numeric_width, cardinalities, width, heads, depth, dropout,
                                 kind == "toloka_transformer")
    if pretraining is None:
        raise ValueError(f"Missing TabBERT pretraining for {kind}")
    encoder_config = pretraining["config"]
    encoder = TabBERTEncoder(cardinalities, **encoder_config)
    encoder.load_state_dict(pretraining["encoder"])
    return TabBERTPredictor(encoder, kind.removeprefix("tabbert_"), encoder_config["width"], width,
                            heads, depth, members, dropout)


def probabilities(logits):
    output = torch.sigmoid(logits)
    return output.mean(dim=-1) if logits.ndim == 2 else output


def loss_for_logits(logits, labels):
    targets = labels[:, None].expand_as(logits) if logits.ndim == 2 else labels
    return F.binary_cross_entropy_with_logits(logits, targets)
