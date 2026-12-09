"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import { fetchNodes, registerNode, removeNode, updateNode } from "./node-api"
import type { Node, NodeRegistration } from "./node-types"

/** Node-agents send a heartbeat every 30 seconds, so refreshing as often keeps status and capacity current. */
const SECONDS_BETWEEN_REFRESHES = 30

const nodeQueryKeys = {
  allNodes: ["nodes"] as const,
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
  return useMutation({
    mutationFn: removeNode,
    onSuccess: (_nothing, removedNodeId) => {
      queryClient.setQueryData<Node[]>(nodeQueryKeys.allNodes, (currentNodes = []) =>
        currentNodes.filter((node) => node.id !== removedNodeId)
      )
      return queryClient.invalidateQueries({ queryKey: nodeQueryKeys.allNodes })
    },
  })
}

export function useUpdateNode() {
  return useMutation({ mutationFn: updateNode, onSuccess: useShowUpdatedNode() })
}
