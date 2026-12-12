"""
Contrastive Relational Graph Attention Network (Contrastive-RGAT)
Implements dual-objective learning: Multi-label vulnerability classification +
InfoNCE contrastive loss to enforce representation invariance across adversarial variants.
"""

import tensorflow as tf
from tensorflow.keras import layers, Model
from gnn_model.rgat_layer import RelationalGraphAttentionLayer


class ContrastiveRGAT(Model):
    """
    End-to-end Graph Neural Network architecture for smart contract auditing.
    Outputs:
      - graph_embedding (z): invariant 32-dim latent space representation
      - logits / probabilities: multi-label prediction across vulnerability classes
    """
    def __init__(self, in_features: int = 11, hidden_dim: int = 32, num_classes: int = 3, **kwargs):
        super().__init__(**kwargs)
        self.rgat1 = RelationalGraphAttentionLayer(in_features=in_features, out_features=hidden_dim, num_relations=4)
        self.rgat2 = RelationalGraphAttentionLayer(in_features=hidden_dim, out_features=hidden_dim, num_relations=4)

        # Graph pooling projection
        self.pool_gate = layers.Dense(1, activation="sigmoid")
        self.proj_head = layers.Dense(hidden_dim, activation=None)  # L2 normalized embedding head

        # Multi-label classification head
        self.classifier = layers.Dense(num_classes, activation="sigmoid")

    def call(self, x, edge_index, edge_type, training=False):
        """
        x: [N, in_features]
        edge_index: [2, E]
        edge_type: [E]
        """
        h1 = self.rgat1(x, edge_index, edge_type)
        h2 = self.rgat2(h1, edge_index, edge_type)

        # Global attention pooling
        gate = self.pool_gate(h2)  # [N, 1]
        weighted_h = h2 * gate
        graph_embed = tf.reduce_sum(weighted_h, axis=0, keepdims=True) / (tf.reduce_sum(gate, axis=0, keepdims=True) + 1e-8)  # [1, hidden_dim]

        # Normalized projection for contrastive loss
        z = tf.math.l2_normalize(self.proj_head(graph_embed), axis=-1)  # [1, hidden_dim]

        # Vulnerability classification probabilities
        preds = self.classifier(graph_embed)  # [1, num_classes]

        return z, preds

    @staticmethod
    def infonce_loss(z_clean: tf.Tensor, z_adv: tf.Tensor, negatives: tf.Tensor, tau: float = 0.1) -> tf.Tensor:
        """
        InfoNCE Contrastive Mutual Information Maximization:
        Maximizes agreement between clean and adversarially perturbed twins (z_clean, z_adv),
        while repelling unrelated negative contract embeddings.
        """
        # Cosine similarity of positive pair
        pos_sim = tf.reduce_sum(z_clean * z_adv, axis=-1) / tau  # [1]

        # Cosine similarities of negative pairs
        if tf.shape(negatives)[0] > 0:
            neg_sim = tf.matmul(z_clean, negatives, transpose_b=True) / tau  # [1, num_neg]
            logits = tf.concat([tf.expand_dims(pos_sim, -1), neg_sim], axis=-1)  # [1, 1 + num_neg]
        else:
            logits = tf.expand_dims(pos_sim, -1)

        labels = tf.zeros([tf.shape(logits)[0]], dtype=tf.int32)
        loss = tf.nn.sparse_softmax_cross_entropy_with_logits(labels=labels, logits=logits)
        return tf.reduce_mean(loss)

    @staticmethod
    def counterfactual_regularization(z_factual: tf.Tensor, z_counterfactual: tf.Tensor, expected_flip: bool = True) -> tf.Tensor:
        """
        Enforces that intervening on causal root cause (e.g. adding mutex guard)
        causes a significant, directional shift in latent embedding space.
        """
        sim = tf.reduce_sum(z_factual * z_counterfactual, axis=-1)
        if expected_flip:
            # Latent representations must diverge across decision boundary
            cf_loss = tf.maximum(0.0, sim - 0.5)
        else:
            cf_loss = tf.maximum(0.0, 1.0 - sim)
        return tf.reduce_mean(cf_loss)
