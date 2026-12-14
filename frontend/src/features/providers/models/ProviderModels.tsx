import { Badge, Flex, Table, Text, Tooltip } from "@radix-ui/themes";
import { Brain, Check, Image as ImageIcon, Pencil, Trash2 } from "lucide-react";
import { DataTable } from "../../../components/ui";
import { formatContext, formatNumber } from "../../../lib/format";
import { protocols } from "../provider-protocols";
import type { Model, Provider } from "../types";

function showsReasoning(model: Model) {
  return model.supports_reasoning ?? model.reasoning_levels.length > 0;
}

export function ProviderModels({
  models,
  provider,
  visibilityPending,
  onVisibilityChange,
  onEdit,
  onDelete,
}: {
  models: Model[];
  provider: Provider;
  visibilityPending: boolean;
  onVisibilityChange: (model: Model, visible: boolean) => void;
  onEdit: (model: Model) => void;
  onDelete: (model: Model) => void;
}) {
  return (
    <DataTable
      headers={["模型", "上下文", "能力", "可见", "操作"]}
      className="model-table"
      columnWidths={["auto", 112, 200, 64, 96]}
    >
      {models.map((model) => (
        <Table.Row key={model.route_id}>
          <Table.RowHeaderCell>
            <Flex direction="column" gap="1">
              <Text weight="medium" size="2">
                {model.display_name}
              </Text>
              <Text size="1" color="gray" className="mono">
                {model.native_model_id}
              </Text>
              {model.sources.listed === false && (
                <Badge size="1" color="amber" variant="soft">
                  上游未列出
                </Badge>
              )}
            </Flex>
          </Table.RowHeaderCell>
          <Table.Cell>
            <Tooltip
              content={
                model.context_length
                  ? `上下文上限 ${formatNumber(model.context_length)} tokens`
                  : "上下文未知"
              }
            >
              <Text size="2" className="mono">
                {formatContext(model.context_length)}
              </Text>
            </Tooltip>
          </Table.Cell>
          <Table.Cell>
            <Flex gap="2" align="center" wrap="wrap">
              {model.input_modalities.includes("image") && (
                <span className="model-capability">
                  <ImageIcon size={13} />
                  视觉
                </span>
              )}
              {showsReasoning(model) && (
                <Tooltip
                  content={
                    model.reasoning_levels.length
                      ? `档位：${model.reasoning_levels.join(" · ")}`
                      : "支持推理，具体档位未知"
                  }
                >
                  <span className="model-capability">
                    <Brain size={13} />
                    推理
                  </span>
                </Tooltip>
              )}
              {model.protocol && model.protocol !== provider.protocol && (
                <Tooltip content="单模型出站协议覆盖">
                  <Badge size="1" color="amber" variant="soft">
                    {protocols[model.protocol]}
                  </Badge>
                </Tooltip>
              )}
              {!model.input_modalities.includes("image") &&
                !showsReasoning(model) &&
                (!model.protocol || model.protocol === provider.protocol) && (
                  <Text size="2" color="gray">
                    —
                  </Text>
                )}
            </Flex>
          </Table.Cell>
          <Table.Cell>
            <Tooltip content={model.visible ? "向客户端展示" : "已隐藏"}>
              <button
                type="button"
                role="switch"
                aria-checked={model.visible}
                aria-label={`${model.display_name} 可见性`}
                className="model-visibility"
                disabled={visibilityPending}
                onClick={() => onVisibilityChange(model, !model.visible)}
              >
                <Check size={15} />
              </button>
            </Tooltip>
          </Table.Cell>
          <Table.Cell>
            <div className="model-row-actions">
              <Tooltip content="编辑模型">
                <button
                  type="button"
                  className="workspace-icon-action"
                  aria-label={`编辑 ${model.display_name}`}
                  onClick={() => onEdit(model)}
                >
                  <Pencil size={16} />
                </button>
              </Tooltip>
              <Tooltip content="删除模型">
                <button
                  type="button"
                  className="workspace-icon-action danger"
                  aria-label={`删除 ${model.display_name}`}
                  onClick={() => onDelete(model)}
                >
                  <Trash2 size={16} />
                </button>
              </Tooltip>
            </div>
          </Table.Cell>
        </Table.Row>
      ))}
    </DataTable>
  );
}
