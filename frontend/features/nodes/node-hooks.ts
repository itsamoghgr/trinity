"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useReloadInstances } from "@/features/instances/instance-hooks"
import { useSession } from "@/features/session/session-hooks"
import { ApiError } from "@/lib/api-client"

import {
  fetchJoinCode,
  fetchNode,
  fetchNodes,
  registerNode,
  removeNode,
  replaceJoinCode,
  restartInferenceEngine,
  updateNode,
} from "./node-api"
import type { Node, NodeJoinCode, NodeRegistration } from "./node-types"

/** Node-agents send a heartbeat every 30 seconds, so refreshing as often keeps status and capacity current. */
const SECONDS_BETWEEN_REFRESHES = 30

/** While exo starts, its page asks more often, so "Starting" turns into "Running" soon after it happens. */
const SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING = 5

const nodeQueryKeys = {
  allNodes: ["nodes"] as const,
  joinCode: ["nodes", "join-code"] as const,
  oneNode: (nodeId: string) => ["nodes", "one", nodeId] as const,
}

/** exo is on its way to what the switch says: starting, or still running after being switched off. */
function isLanguageModelSwitchPending(node: Node): boolean {
  const state = node.inference_engine.state
  if (node.runs_language_models) {
    return state === "off" || state === "starting"
  }
  return state === "running" || state === "starting"
}

/** The office Macs. Only loads for people allowed to see them. */
export function useNodes() {
  const session = useSession()
  const canViewNodes = useHasPermission("nodes.view")
  return useQuery({
    queryKey: nodeQueryKeys.allNodes,
    queryFn: fetchNodes,
    enabled: session.status === "signed-in" && canViewNodes,
    refetchInterval: SECONDS_BETWEEN_REFRESHES * 1000,
  })
}

/** One Mac, for its own page. Refreshes every 30 seconds, and every 5 while exo is starting or stopping. */
export function useNode(nodeId: string) {
  const session = useSession()
  const canViewNodes = useHasPermission("nodes.view")
  return useQuery({
    queryKey: nodeQueryKeys.oneNode(nodeId),
    queryFn: () => fetchNode(nodeId),
    enabled: session.status === "signed-in" && canViewNodes,
    // Not found (removed, or a wrong link) will not change by asking again.
    retry: (failureCount, error) => !(error instanceof ApiError && error.status === 404) && failureCount < 3,
    refetchInterval: (query) =>
      (query.state.data && isLanguageModelSwitchPending(query.state.data)
        ? SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING
        : SECONDS_BETWEEN_REFRESHES) * 1000,
  })
}

/** The Mac was removed, or the link is wrong. */
export function isNodeNotFound(error: Error | null): boolean {
  return error instanceof ApiError && error.status === 404
}

/** Show the changed Mac in the list and on its page straight away, then reload them. */
function useShowUpdatedNode() {
  const queryClient = useQueryClient()
  return (updatedNode: Node) => {
    queryClient.setQueryData(nodeQueryKeys.oneNode(updatedNode.id), updatedNode)
    queryClient.setQueryData<Node[]>(nodeQueryKeys.allNodes, (currentNodes = []) => {
      const isNew = !currentNodes.some((node) => node.id === updatedNode.id)
      return isNew
        ? [...currentNodes, updatedNode]
        : currentNodes.map((node) => (node.id === updatedNode.id ? updatedNode : node))
    })
    return queryClient.invalidateQueries({ queryKey: nodeQueryKeys.allNodes })
  }
}

export function useRegisterNode() {
  const showUpdatedNode = useShowUpdatedNode()
  return useMutation({
    mutationFn: registerNode,
    onSuccess: (registration: NodeRegistration) => showUpdatedNode(registration.node),
  })
}

export function useRemoveNode() {
  const queryClient = useQueryClient()
  const reloadInstances = useReloadInstances()
  return useMutation({
    mutationFn: removeNode,
    onSuccess: (_nothing, { nodeId, removeInstances }) => {
      queryClient.setQueryData<Node[]>(nodeQueryKeys.allNodes, (currentNodes = []) =>
        currentNodes.filter((node) => node.id !== nodeId)
      )
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: nodeQueryKeys.allNodes }),
        removeInstances ? reloadInstances() : undefined,
      ])
    },
  })
}

export function useUpdateNode() {
  return useMutation({ mutationFn: updateNode, onSuccess: useShowUpdatedNode() })
}

export function useRestartInferenceEngine() {
  return useMutation({ mutationFn: restartInferenceEngine, onSuccess: useShowUpdatedNode() })
}

/** The join code a Mac needs to add itself. Only loads when asked for (the Add Mac dialog is open). */
export function useJoinCode({ enabled }: { enabled: boolean }) {
  return useQuery({ queryKey: nodeQueryKeys.joinCode, queryFn: fetchJoinCode, enabled })
}

export function useReplaceJoinCode() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: replaceJoinCode,
    onSuccess: (joinCode: NodeJoinCode) => queryClient.setQueryData(nodeQueryKeys.joinCode, joinCode),
  })
}
