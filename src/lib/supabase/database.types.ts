export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[];

export type Database = {
  public: {
    Tables: {
      agent_actions: {
        Row: {
          action: string;
          agent: string;
          at: string;
          confidence: number | null;
          decided_by: string | null;
          human_decision: string | null;
          id: string;
          reason: string | null;
          target_id: string | null;
          target_table: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          action: string;
          agent: string;
          at?: string;
          confidence?: number | null;
          decided_by?: string | null;
          human_decision?: string | null;
          id?: string;
          reason?: string | null;
          target_id?: string | null;
          target_table: string;
          utility_id: string;
        };
        Update: {
          action?: string;
          agent?: string;
          at?: string;
          confidence?: number | null;
          decided_by?: string | null;
          human_decision?: string | null;
          id?: string;
          reason?: string | null;
          target_id?: string | null;
          target_table?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "agent_actions_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      circuits: {
        Row: {
          created_at: string;
          id: string;
          name: string;
          nerc_covered: boolean | null;
          owner_utility: string | null;
          segment_group_id: string | null;
          updated_at: string;
          utility_id: string;
          voltage_kv: number;
        };
        ComputedFields: never;
        Insert: {
          created_at?: string;
          id?: string;
          name: string;
          nerc_covered?: never;
          owner_utility?: string | null;
          segment_group_id?: string | null;
          updated_at?: string;
          utility_id: string;
          voltage_kv: number;
        };
        Update: {
          created_at?: string;
          id?: string;
          name?: string;
          nerc_covered?: never;
          owner_utility?: string | null;
          segment_group_id?: string | null;
          updated_at?: string;
          utility_id?: string;
          voltage_kv?: number;
        };
        Relationships: [
          {
            foreignKeyName: "circuits_segment_group_id_fkey";
            columns: ["segment_group_id"];
            isOneToOne: false;
            referencedRelation: "segment_groups";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "circuits_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      crews: {
        Row: {
          base_lat: number | null;
          base_location: string | null;
          base_lon: number | null;
          contractor: string | null;
          created_at: string;
          id: string;
          name: string;
          status: string;
          type: string;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          base_lat?: number | null;
          base_location?: string | null;
          base_lon?: number | null;
          contractor?: string | null;
          created_at?: string;
          id?: string;
          name: string;
          status?: string;
          type: string;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          base_lat?: number | null;
          base_location?: string | null;
          base_lon?: number | null;
          contractor?: string | null;
          created_at?: string;
          id?: string;
          name?: string;
          status?: string;
          type?: string;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "crews_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      findings: {
        Row: {
          ai_confidence: number | null;
          category: string;
          clearance_ft: number | null;
          created_at: string;
          days_to_violation: number | null;
          detected_at: string;
          dismissed_reason: string | null;
          est_cost_avoided_usd: number | null;
          first_seen_at: string;
          geom: unknown;
          growth_ft_per_yr: number | null;
          id: string;
          lat: number | null;
          lon: number | null;
          media_ids: string[];
          patrol_id: string | null;
          required_clearance_ft: number | null;
          reviewed_by: string | null;
          segment_id: string;
          severity: number;
          span_id: string | null;
          status: string;
          suggested_fix: string | null;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          ai_confidence?: number | null;
          category: string;
          clearance_ft?: number | null;
          created_at?: string;
          days_to_violation?: number | null;
          detected_at?: string;
          dismissed_reason?: string | null;
          est_cost_avoided_usd?: number | null;
          first_seen_at?: string;
          geom?: never;
          growth_ft_per_yr?: number | null;
          id?: string;
          lat?: number | null;
          lon?: number | null;
          media_ids?: string[];
          patrol_id?: string | null;
          required_clearance_ft?: number | null;
          reviewed_by?: string | null;
          segment_id: string;
          severity: number;
          span_id?: string | null;
          status?: string;
          suggested_fix?: string | null;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          ai_confidence?: number | null;
          category?: string;
          clearance_ft?: number | null;
          created_at?: string;
          days_to_violation?: number | null;
          detected_at?: string;
          dismissed_reason?: string | null;
          est_cost_avoided_usd?: number | null;
          first_seen_at?: string;
          geom?: never;
          growth_ft_per_yr?: number | null;
          id?: string;
          lat?: number | null;
          lon?: number | null;
          media_ids?: string[];
          patrol_id?: string | null;
          required_clearance_ft?: number | null;
          reviewed_by?: string | null;
          segment_id?: string;
          severity?: number;
          span_id?: string | null;
          status?: string;
          suggested_fix?: string | null;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "findings_patrol_id_fkey";
            columns: ["patrol_id"];
            isOneToOne: false;
            referencedRelation: "patrols";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "findings_segment_id_fkey";
            columns: ["segment_id"];
            isOneToOne: false;
            referencedRelation: "segments";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "findings_span_id_fkey";
            columns: ["span_id"];
            isOneToOne: false;
            referencedRelation: "spans";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "findings_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      media: {
        Row: {
          captured_at: string | null;
          created_at: string;
          geom: unknown;
          heading: number | null;
          id: string;
          kind: string;
          lat: number | null;
          lon: number | null;
          patrol_id: string | null;
          segment_id: string | null;
          span_id: string | null;
          url: string;
          utility_id: string;
          work_order_id: string | null;
        };
        ComputedFields: never;
        Insert: {
          captured_at?: string | null;
          created_at?: string;
          geom?: never;
          heading?: number | null;
          id?: string;
          kind?: string;
          lat?: number | null;
          lon?: number | null;
          patrol_id?: string | null;
          segment_id?: string | null;
          span_id?: string | null;
          url: string;
          utility_id: string;
          work_order_id?: string | null;
        };
        Update: {
          captured_at?: string | null;
          created_at?: string;
          geom?: never;
          heading?: number | null;
          id?: string;
          kind?: string;
          lat?: number | null;
          lon?: number | null;
          patrol_id?: string | null;
          segment_id?: string | null;
          span_id?: string | null;
          url?: string;
          utility_id?: string;
          work_order_id?: string | null;
        };
        Relationships: [
          {
            foreignKeyName: "media_patrol_id_fkey";
            columns: ["patrol_id"];
            isOneToOne: false;
            referencedRelation: "patrols";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "media_segment_id_fkey";
            columns: ["segment_id"];
            isOneToOne: false;
            referencedRelation: "segments";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "media_span_id_fkey";
            columns: ["span_id"];
            isOneToOne: false;
            referencedRelation: "spans";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "media_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "media_work_order_id_fkey";
            columns: ["work_order_id"];
            isOneToOne: false;
            referencedRelation: "work_orders";
            referencedColumns: ["id"];
          },
        ];
      };
      patrols: {
        Row: {
          coverage_pct: number | null;
          created_at: string;
          drone_id: string | null;
          flown_at: string | null;
          id: string;
          pilot_id: string | null;
          segment_ids: string[];
          sensor: string;
          status: string;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          coverage_pct?: number | null;
          created_at?: string;
          drone_id?: string | null;
          flown_at?: string | null;
          id?: string;
          pilot_id?: string | null;
          segment_ids?: string[];
          sensor?: string;
          status?: string;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          coverage_pct?: number | null;
          created_at?: string;
          drone_id?: string | null;
          flown_at?: string | null;
          id?: string;
          pilot_id?: string | null;
          segment_ids?: string[];
          sensor?: string;
          status?: string;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "patrols_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      profiles: {
        Row: {
          created_at: string;
          crew_id: string | null;
          full_name: string | null;
          id: string;
          role: string;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          created_at?: string;
          crew_id?: string | null;
          full_name?: string | null;
          id: string;
          role?: string;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          created_at?: string;
          crew_id?: string | null;
          full_name?: string | null;
          id?: string;
          role?: string;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "profiles_crew_id_fkey";
            columns: ["crew_id"];
            isOneToOne: false;
            referencedRelation: "crews";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "profiles_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      segment_groups: {
        Row: {
          created_at: string;
          id: string;
          name: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          created_at?: string;
          id?: string;
          name: string;
          utility_id: string;
        };
        Update: {
          created_at?: string;
          id?: string;
          name?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "segment_groups_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      segments: {
        Row: {
          circuit_id: string;
          created_at: string;
          days_to_violation: number | null;
          geometry: unknown;
          id: string;
          last_patrol_at: string | null;
          length_mi: number | null;
          name: string | null;
          next_patrol_due: string | null;
          risk_level: string;
          risk_score: number;
          row_width_ft: number | null;
          structure_from: string | null;
          structure_to: string | null;
          terrain: string | null;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          circuit_id: string;
          created_at?: string;
          days_to_violation?: number | null;
          geometry?: unknown;
          id?: string;
          last_patrol_at?: string | null;
          length_mi?: number | null;
          name?: string | null;
          next_patrol_due?: string | null;
          risk_level?: string;
          risk_score?: number;
          row_width_ft?: number | null;
          structure_from?: string | null;
          structure_to?: string | null;
          terrain?: string | null;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          circuit_id?: string;
          created_at?: string;
          days_to_violation?: number | null;
          geometry?: unknown;
          id?: string;
          last_patrol_at?: string | null;
          length_mi?: number | null;
          name?: string | null;
          next_patrol_due?: string | null;
          risk_level?: string;
          risk_score?: number;
          row_width_ft?: number | null;
          structure_from?: string | null;
          structure_to?: string | null;
          terrain?: string | null;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "segments_circuit_id_fkey";
            columns: ["circuit_id"];
            isOneToOne: false;
            referencedRelation: "circuits";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "segments_structure_from_fkey";
            columns: ["structure_from"];
            isOneToOne: false;
            referencedRelation: "structures";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "segments_structure_to_fkey";
            columns: ["structure_to"];
            isOneToOne: false;
            referencedRelation: "structures";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "segments_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      spans: {
        Row: {
          clearance_ft: number | null;
          created_at: string;
          days_to_violation: number | null;
          id: string;
          length_ft: number | null;
          segment_id: string;
          structure_from_id: string | null;
          structure_to_id: string | null;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          clearance_ft?: number | null;
          created_at?: string;
          days_to_violation?: number | null;
          id?: string;
          length_ft?: number | null;
          segment_id: string;
          structure_from_id?: string | null;
          structure_to_id?: string | null;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          clearance_ft?: number | null;
          created_at?: string;
          days_to_violation?: number | null;
          id?: string;
          length_ft?: number | null;
          segment_id?: string;
          structure_from_id?: string | null;
          structure_to_id?: string | null;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "spans_segment_id_fkey";
            columns: ["segment_id"];
            isOneToOne: false;
            referencedRelation: "segments";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "spans_structure_from_id_fkey";
            columns: ["structure_from_id"];
            isOneToOne: false;
            referencedRelation: "structures";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "spans_structure_to_id_fkey";
            columns: ["structure_to_id"];
            isOneToOne: false;
            referencedRelation: "structures";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "spans_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      structures: {
        Row: {
          circuit_id: string;
          created_at: string;
          geom: unknown;
          id: string;
          lat: number;
          lon: number;
          number: string;
          type: string | null;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          circuit_id: string;
          created_at?: string;
          geom?: never;
          id?: string;
          lat: number;
          lon: number;
          number: string;
          type?: string | null;
          utility_id: string;
        };
        Update: {
          circuit_id?: string;
          created_at?: string;
          geom?: never;
          id?: string;
          lat?: number;
          lon?: number;
          number?: string;
          type?: string | null;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "structures_circuit_id_fkey";
            columns: ["circuit_id"];
            isOneToOne: false;
            referencedRelation: "circuits";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "structures_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
      utilities: {
        Row: {
          created_at: string;
          id: string;
          name: string;
          slug: string;
        };
        ComputedFields: never;
        Insert: {
          created_at?: string;
          id?: string;
          name: string;
          slug: string;
        };
        Update: {
          created_at?: string;
          id?: string;
          name?: string;
          slug?: string;
        };
        Relationships: [];
      };
      work_orders: {
        Row: {
          after_media_ids: string[];
          approved_by: string | null;
          before_media_ids: string[];
          closed_at: string | null;
          closeout_check: string | null;
          created_at: string;
          created_by_agent: string | null;
          crew_id: string | null;
          due_by: string | null;
          finding_ids: string[];
          id: string;
          notes: string | null;
          priority: string;
          segment_ids: string[];
          status: string;
          updated_at: string;
          utility_id: string;
        };
        ComputedFields: never;
        Insert: {
          after_media_ids?: string[];
          approved_by?: string | null;
          before_media_ids?: string[];
          closed_at?: string | null;
          closeout_check?: string | null;
          created_at?: string;
          created_by_agent?: string | null;
          crew_id?: string | null;
          due_by?: string | null;
          finding_ids?: string[];
          id?: string;
          notes?: string | null;
          priority?: string;
          segment_ids?: string[];
          status?: string;
          updated_at?: string;
          utility_id: string;
        };
        Update: {
          after_media_ids?: string[];
          approved_by?: string | null;
          before_media_ids?: string[];
          closed_at?: string | null;
          closeout_check?: string | null;
          created_at?: string;
          created_by_agent?: string | null;
          crew_id?: string | null;
          due_by?: string | null;
          finding_ids?: string[];
          id?: string;
          notes?: string | null;
          priority?: string;
          segment_ids?: string[];
          status?: string;
          updated_at?: string;
          utility_id?: string;
        };
        Relationships: [
          {
            foreignKeyName: "work_orders_crew_id_fkey";
            columns: ["crew_id"];
            isOneToOne: false;
            referencedRelation: "crews";
            referencedColumns: ["id"];
          },
          {
            foreignKeyName: "work_orders_utility_id_fkey";
            columns: ["utility_id"];
            isOneToOne: false;
            referencedRelation: "utilities";
            referencedColumns: ["id"];
          },
        ];
      };
    };
    Views: {
      [_ in never]: never;
    };
    Functions: {
      daitch_mokotoff: { Args: { "": string }; Returns: string[] };
      dmetaphone: { Args: { "": string }; Returns: string };
      dmetaphone_alt: { Args: { "": string }; Returns: string };
      risk_level_for: { Args: { score: number }; Returns: string };
      soundex: { Args: { "": string }; Returns: string };
      text_soundex: { Args: { "": string }; Returns: string };
    };
    Enums: {
      [_ in never]: never;
    };
    CompositeTypes: {
      [_ in never]: never;
    };
  };
};

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">;

type DefaultSchema = DatabaseWithoutInternals[Extract<
  keyof Database,
  "public"
>];

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals;
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals;
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R;
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R;
      }
      ? R
      : never
    : never;

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals;
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals;
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I;
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I;
      }
      ? I
      : never
    : never;

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals;
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals;
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U;
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U;
      }
      ? U
      : never
    : never;

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals;
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals;
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never;

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals;
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals;
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never;

export const Constants = {
  public: {
    Enums: {},
  },
} as const;
