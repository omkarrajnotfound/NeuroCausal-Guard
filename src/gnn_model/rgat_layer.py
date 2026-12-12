"""
Relational Graph Attention Network (RGAT) Layer
Implements multi-relational message passing with attention across
heterogeneous edge types (CDG, DFG, STORAGE_DEP, CFG).
"""

import numpy as np
import tensorflow as tf
from tensorflow.keras import layers


class RelationalGraphAttentionLayer(layers.Layer):
    """
    RGAT Layer:
    Computes relation-specific linear transformations and attention coefficients
    over heterogeneous graph relations.
    """
    def __init__(self, in_features: int, out_features: int, num_relations: int = 4, num_heads: int = 2, **kwargs):
        super().__init__(**kwargs)
        self.in_features = in_features
        self.out_features = out_features
        self.num_relations = num_relations
        self.num_heads = num_heads
        self.head_dim = out_features // num_heads

    def build(self, input_shape):
        # Relation-specific weight matrices: [num_relations, in_features, out_features]
        self.w_relation = self.add_weight(
            name="w_relation",
            shape=(self.num_relations, self.in_features, self.out_features),
            initializer="glorot_uniform",
            trainable=True
        )
        # Relation-specific attention vectors: [num_relations, 2 * head_dim]
        self.att_relation = self.add_weight(
            name="att_relation",
            shape=(self.num_relations, 2 * self.out_features),
            initializer="glorot_uniform",
            trainable=True
        )
        # Self-loop transformation
        self.w_self = self.add_weight(
            name="w_self",
            shape=(self.in_features, self.out_features),
            initializer="glorot_uniform",
            trainable=True
        )
        self.bias = self.add_weight(
            name="bias",
            shape=(self.out_features,),
            initializer="zeros",
            trainable=True
        )
        super().build(input_shape)

    def call(self, x, edge_index, edge_type):
        """
        x: [N, in_features]
        edge_index: [2, E] (source, target indices)
        edge_type: [E] (relation id in {0, ..., num_relations - 1})
        """
        num_nodes = tf.shape(x)[0]
        num_edges = tf.shape(edge_index)[1]

        # Self-loop contribution: [N, out_features]
        out = tf.matmul(x, self.w_self)

        if num_edges > 0:
            src = edge_index[0]
            dst = edge_index[1]

            # Gather source and target node representations
            x_src = tf.gather(x, src)
            x_dst = tf.gather(x, dst)

            # Compute relation-specific transformed features
            w_r = tf.gather(self.w_relation, edge_type)  # [E, in_feat, out_feat]
            h_src = tf.squeeze(tf.matmul(tf.expand_dims(x_src, 1), w_r), axis=1)  # [E, out_feat]
            h_dst = tf.squeeze(tf.matmul(tf.expand_dims(x_dst, 1), w_r), axis=1)  # [E, out_feat]

            # Attention scores: a_r^T [h_src || h_dst]
            cat_features = tf.concat([h_src, h_dst], axis=-1)  # [E, 2 * out_feat]
            att_vec = tf.gather(self.att_relation, edge_type)  # [E, 2 * out_feat]
            raw_scores = tf.reduce_sum(cat_features * att_vec, axis=-1)  # [E]
            scores = tf.nn.leaky_relu(raw_scores, alpha=0.2)
            alpha = tf.exp(scores)

            # Sum attention weights per destination node for normalization
            denom = tf.math.unsorted_segment_sum(alpha, dst, num_segments=num_nodes) + 1e-8
            denom_per_edge = tf.gather(denom, dst)
            norm_alpha = tf.expand_dims(alpha / denom_per_edge, -1)  # [E, 1]

            # Weighted message passing
            messages = h_src * norm_alpha
            agg_messages = tf.math.unsorted_segment_sum(messages, dst, num_segments=num_nodes)
            out = out + agg_messages

        out = tf.nn.elu(out + self.bias)
        return out
