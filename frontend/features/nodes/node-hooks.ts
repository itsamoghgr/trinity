"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useReloadInstances } from "@/features/instances/instance-hooks"
import { useSession } from "@/features/session/session-hooks"

import { fetchJoinCode, fetchNodes, registerNode, removeNode, replaceJoinCode, updateNode } from "./node-api"
import type { Node, NodeJoinCode, NodeRegistration } from "./node-types"

/** Node-agents send a heartbeat every 30 seconds, so refreshing as often keeps status and capacity current. */
const SECONDS_BETWEEN_REFRESHES = 30

const nodeQueryKeys = {
  allNodes: ["nodes"] as const,
  joinCode: ["nodes", "join-code"] as const,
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

/** Show the changed Mac in the list straight away, then reload the list. */
function useShowUpdatedNode() {
  const queryClient = useQueryClient()
  return (updatedNode: Node) => {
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
