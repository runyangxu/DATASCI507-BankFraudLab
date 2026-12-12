# Model architectures and training settings

The configuration files and saved bundles describe the actual runs. Neural parameter counts were checked against both the checkpoint shapes and the implementation and include frozen parameters. Logistic counts include the fitted one-hot coefficients and intercept. XGBoost reports retained tree, leaf, and split counts. Representatives in the table were selected by each family's highest 2017 AP. [Benchmark configuration](../configs/benchmark.yaml) · [Per-run configuration](../configs/run_configurations.yaml) · [Model sizes](model_sizes.csv)

| Model | Implementation | Representative total / trainable parameters |
|---|---|---:|
| Logistic Regression | Median-imputed and standardized numeric inputs and one-hot categorical inputs with unseen values ignored. Sigmoid linear classifier, LBFGS, C=1, up to 150 iterations. | 77,768 / 77,768 |
| XGBoost | CPU histogram and QuantileDMatrix with continuous and native categorical fields. Binary logistic objective, depth 6, eta 0.15, max_bin 128, up to 250 rounds, validation AP patience 20. The saved model stops at the best round. | 244 trees |
| MLP | 8-dimensional embedding per categorical field, concatenated with numeric inputs. d→64→64→1, GELU, dropout 0.1. | 8,561 / 8,561 |
| TabM | Same tabular encoder. d→64→64→1, ReLU, dropout 0.1, K=8 members. Shared weights with per-member input scaling, output scaling, and bias. | 12,000 / 12,000 |
| LSTM | 16-dimensional categorical embeddings. Flattened category and numeric inputs are projected separately by Linear→GELU→Linear and added at width 64. Two 64-wide LSTM layers, dropout 0.1, final hidden state→1. | 79,137 / 79,137 |
| Toloka Transformer | The dual projections above, with one width-16, four-head, FFN-64 field Transformer before categorical projection. Time encoder uses two causal pre-norm layers, width 64, four heads, FFN 256, GELU, dropout 0.1, final LayerNorm, and 129 learned positions. Last position→1. | 124,209 / 124,209 |
| TabBERT + MLP | Frozen TabBERT, current 64-dimensional event embedding, 64→64→64→1 GELU head with dropout 0.1. | 1,392,753 / 8,385 |
| TabBERT + LSTM | Frozen TabBERT sequence of 64-dimensional event embeddings, two 64-wide LSTM layers, final hidden state→1. | 203,985 / 66,625 |
| TabBERT + TabM | Frozen TabBERT, current 64-dimensional embedding, same K=8 TabM head. | 1,396,224 / 11,856 |
| TabBERT + Transformer | Frozen TabBERT event sequence, then two causal Transformer layers at width 64 with four heads. Last position→1. | 245,777 / 108,417 |

The temporal Transformer right-aligns positional indices and permits attention to valid causal keys. Padding queries receive a diagonal key to avoid entirely masked rows. LSTM shifts each sequence left, packs it by valid length, and returns the final-layer hidden state. TabM computes BCE per member and averages the members' sigmoid probabilities at inference. Other neural models use single-logit BCE. The TabM, Toloka Transformer, and TabBERT names refer to the implementations and settings in this repository.

## Supervised training

Runs use seed 507. Neural models use AdamW at 0.001, default weight decay 0.01, gradient-norm clipping at 2.0, and at most five epochs. A strict improvement in 2017 AP saves a checkpoint. Two successive epochs without improvement trigger early stopping, and the best checkpoint is restored. MLP and TabM use batch size 512 and other neural models use 256. CUDA runs use four loader workers, training shuffle, pinned memory, and nonblocking transfers. The early MLP run was on CPU. Loss is unweighted, and training fractions are stratified by class. XGBoost and Logistic Regression run on CPU. The tuning grid in the YAML describes a separate validation-only sweep. The 110 reported configurations use the parameters saved in their bundles.

## TabBERT pretraining and embeddings

- The encoder samples 250,000 observable 2012–2016 target events without replacement with seed 507, without using labels. Scope, cap, and fields match the associated settings. It caps history, then discards warm-up events from the pretraining sequence. The pretraining budget stays fixed across T4 downstream label fractions.
- Each field has a dedicated mask token, a learned 16-dimensional embedding, and a learned field-type vector. A one-layer field Transformer has width 16, four heads, and FFN 64. Its flattened output projects to a 64-dimensional event. The temporal encoder has two layers, four heads, FFN 256, 129 learned positions, and dropout 0.1.
- Each valid token at least 2 has a 15% chance of replacement by its field-specific mask token. Pretraining uses bidirectional temporal attention within the defined sequence. A linear decoder per field predicts masked tokens. The summed cross-entropy is divided by the number of selected tokens. AdamW uses a 0.001 learning rate, batch size 64, three epochs, and clipping at 2.0.
- Downstream heads discard the decoders, freeze the encoder, use eval mode without gradients, apply causal temporal attention, and extract right-aligned 64-dimensional embeddings at runtime. MLP and TabM consume the current embedding, while LSTM and Transformer consume the valid sequence. Eight encoder checkpoints are shared across runs by scope, length, feature setting, seed, dataset revision, and pretraining settings. [Sharing map](../configs/shared_pretraining.yaml)
