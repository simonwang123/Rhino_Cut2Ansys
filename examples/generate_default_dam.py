from dam_blocking.params import default_parameters
from dam_blocking.quad_mesh import generate_section_blocks
from dam_blocking.rhino_export import create_rhino_breps


def main():
    params = default_parameters()
    blocks = generate_section_blocks(params)
    return create_rhino_breps(blocks, params.axis_length)


if __name__ == "__main__":
    main()
