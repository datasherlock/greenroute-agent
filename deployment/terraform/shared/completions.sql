-- Joins Cloud Logging BigQuery GenAI inference metadata with NDJSON prompt/response
-- payloads stored in Google Cloud Storage via the `completions` external table.
WITH log_refs AS (
  SELECT
    insertId AS insert_id,
    timestamp,
    trace,
    spanId AS span_id,
    labels.gen_ai_conversation_id AS conversation_id,
    labels.gen_ai_input_messages_ref AS input_ref,
    labels.gen_ai_output_messages_ref AS output_ref,
    labels.gen_ai_usage_input_tokens AS usage_input_tokens,
    labels.gen_ai_usage_output_tokens AS usage_output_tokens,
    labels.gen_ai_agent_name AS agent_name,
    labels.gen_ai_response_finish_reasons AS finish_reasons,
    labels.user_id
  FROM `${project_id}.${dataset_id}.gen_ai_client_inference_operation_details`
  WHERE labels.gen_ai_input_messages_ref IS NOT NULL
     OR labels.gen_ai_output_messages_ref IS NOT NULL
),
unpivoted_refs AS (
  SELECT
    insert_id, timestamp, trace, span_id, conversation_id,
    usage_input_tokens, usage_output_tokens, agent_name, finish_reasons, user_id,
    input_ref AS messages_ref_uri, 'input' AS message_type
  FROM log_refs WHERE input_ref IS NOT NULL
  UNION ALL
  SELECT
    insert_id, timestamp, trace, span_id, conversation_id,
    usage_input_tokens, usage_output_tokens, agent_name, finish_reasons, user_id,
    output_ref AS messages_ref_uri, 'output' AS message_type
  FROM log_refs WHERE output_ref IS NOT NULL
)
SELECT
  lr.timestamp,
  lr.insert_id,
  lr.trace,
  lr.span_id,
  lr.conversation_id,
  lr.message_type,
  lr.agent_name,
  lr.usage_input_tokens,
  lr.usage_output_tokens,
  lr.finish_reasons,
  lr.user_id,
  c.role,
  c.index AS message_idx,
  part.type AS part_type,
  part.content,
  part.name AS tool_name,
  part.arguments AS tool_args,
  part.response AS tool_response
FROM unpivoted_refs lr
JOIN `${project_id}.${dataset_id}.${completions_external_table}` c
  ON lr.messages_ref_uri = c._FILE_NAME
CROSS JOIN UNNEST(c.parts) AS part
ORDER BY lr.conversation_id ASC, lr.timestamp ASC, c.index ASC
